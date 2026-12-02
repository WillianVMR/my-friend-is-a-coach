"""What the tests of the probe (`app/publishing/probe.py`) share.

Every client here is connected to the stand-in calendar (`tests/ingestion/fake_calendar.py`)
through `httpx2.MockTransport`. The probe's own way to reach Intervals.icu is replaced,
in every test of this package, by one that fails the test: nothing here can reach the
network. Every event, name, id and key is made up.
"""

import io
import json
import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import httpx2
import pytest

from app.ingestion.intervals import IntervalsClient
from app.publishing import probe
from tests.ingestion import payloads
from tests.ingestion.fake_calendar import FakeCalendar

# 15:00 UTC is 12:00 in São Paulo (UTC-3 all year): today there is 2026-12-02.
NOW = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 2)
# 2026-12-02 less 90 days: 30 back to 2 November, 31 more to 2 October, 30 more to
# 2 September, and one more day forward is 3 September. Plus 30: 29 to the end of
# December and one more is 1 January.
LOOK_BACK = date(2026, 9, 3)
LOOK_AHEAD = date(2027, 1, 1)
# Plus 60: 29 days to 31 December, 31 to 31 January. Plus 90: 31 January plus 28
# days of February plus 2 of March. Both ends included, that is 31 days.
WINDOW_START = date(2027, 1, 31)
WINDOW_END = date(2027, 3, 2)
# The seed below fills 31 January to 3 February: the first free day.
FREE_DAY = date(2027, 2, 4)

KEY = "made-up-probe-key-7f3a9c"

# The probe's marker, written out here rather than taken from the module.
MARKER = "TEST my-friend-is-a-coach probe"

# The athlete's own events, made up. Their names, texts and times must never be printed.
SEEDED_NAMES = (
    "Invented note about a sore knee",
    "Invented easy run by the river",
    "Invented trip to the coast",
    "Invented hill repeats",
)
SEEDED_TEXTS = ("Invented text: the knee felt odd", "- 30m 70%", "- 45m 80%")
SEEDED_TIMES = ("17:45", "16:15")


def seed(calendar: FakeCalendar) -> None:
    """The athlete's own events: two in the 120 days read whole, two at the window's start."""
    calendar.add(
        start_date_local="2026-11-20T00:00:00",
        name=SEEDED_NAMES[0],
        description=SEEDED_TEXTS[0],
    )
    calendar.add(
        start_date_local="2026-12-10T17:45:00",
        category="WORKOUT",
        type="Run",
        name=SEEDED_NAMES[1],
        description=SEEDED_TEXTS[1],
    )
    # Over three days: 31 January, 1 and 2 February, both ends included.
    calendar.add(
        start_date_local="2027-01-31T00:00:00",
        name=SEEDED_NAMES[2],
        end_date_local="2027-02-02T00:00:00",
    )
    calendar.add(
        start_date_local="2027-02-03T16:15:00",
        category="WORKOUT",
        type="Ride",
        name=SEEDED_NAMES[3],
        description=SEEDED_TEXTS[2],
    )


def derived(day: date, attempt: int, role: str) -> str:
    """An id the probe makes, worked out from its definition: uuid5 of the day, attempt, role."""
    return str(uuid.uuid5(probe.NAMESPACE, f"{day.isoformat()}/attempt-{attempt}/{role}"))


@dataclass(frozen=True)
class Outcome:
    code: int
    output: str

    @property
    def lines(self) -> list[str]:
        return self.output.splitlines()

    @property
    def last(self) -> str:
        return self.lines[-1]


Rewrite = Callable[[httpx2.Request, Any], Any]


class Harness:
    """A stand-in calendar, and the probe run against it with everything injected.

    It records what `connect` was asked for, every wait, and every id and uid the
    calendar handed out, and checks every output for anything personal.
    """

    def __init__(self, calendar: FakeCalendar, *, now: datetime = NOW) -> None:
        self.calendar = calendar
        self.now = now
        self.connects: list[tuple[str, bool]] = []
        self.waits: list[float] = []
        # Called with the number of each wait (from 1) once it is recorded.
        self.on_wait: Callable[[int], None] | None = None
        # Changes what the calendar answered before the client reads it.
        self.rewrite: Rewrite | None = None
        self.handed_out_ids: set[int] = set()
        self.handed_out_uids: set[str] = set()
        # Uids sent before the calendar ever handed them out: the probe's own.
        self.sent_first: set[str] = set()
        # What the calendar answered to each write that got an answer it could read.
        self.answers: list[tuple[httpx2.Request, Any]] = []
        self.outputs: list[str] = []

    def connect(self, api_key: str, allow_writes: bool) -> IntervalsClient:
        self.connects.append((api_key, allow_writes))
        return self._client(api_key, allow_writes)

    def writer(self) -> IntervalsClient:
        """A client for a test's own setup, through the same records as the probe's."""
        return self._client(KEY, True)

    def _client(self, api_key: str, allow_writes: bool) -> IntervalsClient:
        return IntervalsClient(
            api_key,
            transport=httpx2.MockTransport(self._handle),
            sleep=self.calendar.sleep,
            allow_writes=allow_writes,
        )

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.content:
            for uid in _values(json.loads(request.content), "uid"):
                if isinstance(uid, str) and uid not in self.handed_out_uids:
                    self.sent_first.add(uid)
        response = self.calendar.handle(request)
        try:
            payload = json.loads(response.read())
        except ValueError:
            return response
        if request.method != "GET":
            self.answers.append((request, payload))
        if request.url.path.endswith("/events") or "/events/" in request.url.path:
            for event_id in _values(payload, "id"):
                if isinstance(event_id, int):
                    self.handed_out_ids.add(event_id)
            for uid in _values(payload, "uid"):
                if isinstance(uid, str):
                    self.handed_out_uids.add(uid)
        if self.rewrite is None:
            return response
        return httpx2.Response(
            response.status_code,
            json=self.rewrite(request, payload),
            headers={
                name: value
                for name, value in response.headers.items()
                if name.lower() not in ("content-length", "content-type")
            },
        )

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        if self.on_wait is not None:
            self.on_wait(len(self.waits))

    def run(self, *argv: str) -> Outcome:
        out = io.StringIO()
        code = probe.main(
            list(argv), connect=self.connect, clock=lambda: self.now, sleep=self.sleep, out=out
        )
        output = out.getvalue()
        self.outputs.append(output)
        self.assert_nothing_personal(output)
        return Outcome(code, output)

    def assert_nothing_personal(self, output: str) -> None:
        for private in (*SEEDED_NAMES, *SEEDED_TEXTS, *SEEDED_TIMES):
            assert private not in output, private
        for private in (payloads.ATHLETE["name"], payloads.ATHLETE["id"], KEY):
            assert private not in output, private
        for event_id in self.handed_out_ids:
            assert not re.search(rf"(?<![\w-]){event_id}(?![\w-])", output), event_id
        for uid in self.handed_out_uids - self.sent_first:
            assert uid not in output, uid

    @property
    def probes_events(self) -> list[dict[str, Any]]:
        """The events on the calendar that are not the athlete's own."""
        own = self.calendar.own_events()
        return [event for event in self.calendar.events if event["id"] not in own]


def _values(payload: Any, key: str) -> Iterator[Any]:
    """Every value under `key` in a JSON payload, at any depth."""
    if isinstance(payload, dict):
        for name, value in payload.items():
            if name == key:
                yield value
            else:
                yield from _values(value, key)
    elif isinstance(payload, list):
        for item in payload:
            yield from _values(item, key)


# --- what a preview showed, against what a run sent ----------------------------------------

Request = tuple[str, str, list[tuple[str, str]], Any]


def shown_writes(preview_output: str) -> dict[int, tuple[str, str]]:
    """The request line and the body the preview printed for each step, by step number."""
    lines = preview_output.splitlines()
    at = next(n for n, line in enumerate(lines) if line.startswith("Ten writes"))
    shown: dict[int, tuple[str, str]] = {}
    while (found := re.fullmatch(r"  Step (\d+), .*:", lines[at + 1])) is not None:
        shown[int(found[1])] = (lines[at + 2].strip(), lines[at + 3].strip())
        at += 3
    return shown


def as_shown(line: str, body: str, filled: dict[str, str]) -> Request:
    """A previewed request with its placeholders filled in: method, path, query, body."""
    for placeholder, value in filled.items():
        line = line.replace(placeholder, value)
        body = body.replace(placeholder, value)
    method, target = line.split(" ", 1)
    path, _, query = target.partition("?")
    pairs = [(pair.split("=", 1)[0], pair.split("=", 1)[1]) for pair in query.split("&") if pair]
    return method, path, pairs, json.loads(body)


def as_sent(request: httpx2.Request) -> Request:
    """A request the stand-in received: method, path under the base URL, query, body."""
    body = json.loads(request.content) if request.content else None
    path = request.url.path.removeprefix("/api/v1")
    return request.method, path, list(request.url.params.multi_items()), body


def steps_run(run_output: str) -> list[int]:
    """The numbers of the steps a run sent, as it says, in order."""
    return [
        int(found[1])
        for line in run_output.splitlines()
        if (found := re.match(r"Step (\d+), ", line)) and "not tried, because" not in line
    ]


def verdicts(run_output: str) -> dict[str, str]:
    lines = run_output.splitlines()
    at = lines.index("Verdicts:")
    found: dict[str, str] = {}
    for line in lines[at + 1 :]:
        if not line.startswith("  "):
            break
        question, _, answer = line.strip().partition(": ")
        found[question] = answer
    return found


@pytest.fixture(autouse=True)
def _nothing_reaches_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test of the probe may build a real client, and no developer's key may leak in."""

    def refuse(api_key: str, allow_writes: bool) -> IntervalsClient:
        pytest.fail("a test of the probe tried to connect to the real Intervals.icu")

    monkeypatch.setattr(probe, "connect_to_intervals", refuse)
    monkeypatch.delenv("INTERVALS_API_KEY", raising=False)


@pytest.fixture
def make_harness(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Harness]]:
    """Harnesses around seeded stand-in calendars (FakeCalendar's switches).

    The key is in the environment. At the end, no calendar saw a violation and the
    athlete's own events are as they were added.
    """
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)
    made: list[Harness] = []

    def make(*, now: datetime = NOW, seeded: bool = True, **switches: Any) -> Harness:
        calendar = FakeCalendar(**switches)
        if seeded:
            seed(calendar)
        harness = Harness(calendar, now=now)
        made.append(harness)
        return harness

    yield make
    for harness in made:
        assert harness.calendar.violations == [], harness.calendar.violations
        harness.calendar.assert_own_events_untouched()


@pytest.fixture
def harness(make_harness: Callable[..., Harness]) -> Harness:
    return make_harness()
