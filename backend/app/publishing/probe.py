"""The probe of spec 14.2: what Intervals.icu does with events written with a personal key.

    uv run python -m app.publishing.probe [--env-file PATH] [--attempt N]

The API's description says that matching an update or a delete on `external_id`
works only for events "created by the same OAuth application", and a personal API
key belongs to no application. The probe settles that, and what was read with it
(spec 14.2, "How it is tried", point 4), with two made-up test events on one day
from 60 to 90 days ahead.

This version only previews: it reads the athlete and the calendar with a client
that cannot write, chooses the day, and prints every request a run would send.

It needs INTERVALS_API_KEY, from the environment or from the file named with
--env-file (the environment wins); no other file is read, and no other setting
and no database is touched. It prints counts, field names, days, yes and no, and
its own made-up events, never a name, a text, an id or a time of the athlete's,
so the output can be pasted into a chat.
"""

import argparse
import json
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as wall_clock
from enum import Enum
from pathlib import Path
from typing import Any, Literal, TextIO
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.ingestion.intervals import (
    BASE_URL,
    IntervalsClient,
    IntervalsError,
    IntervalsUnexpectedResponse,
)
from app.ingestion.schemas import Event, EventToSend

COMMAND = "uv run python -m app.publishing.probe"

# Every name the probe writes begins with this, and the cleanup knows its events by it.
MARKER = "TEST my-friend-is-a-coach probe"
FIRST_LINE = "Test event written by the probe of my-friend-is-a-coach. Safe to delete."

# The probe's ids are derived from this, the day and the attempt: the preview shows
# the very ids a run sends, and the cleanup can tell them later.
NAMESPACE = uuid.UUID("8d0c4f2e-6b1a-4e57-9c3d-2a7f5e9b1c60")
ATTEMPTS = range(1, 100)

# Days after today in the athlete's zone, both included.
WINDOW_FIRST_DAY = 60
WINDOW_LAST_DAY = 90
# Read whole before anything is written, to see that real events can be parsed.
LOOK_BACK_DAYS = 90
LOOK_AHEAD_DAYS = 30

WAIT_SECONDS = 0.5
CLEANUP_READ_TRIES = 3

# The window is read without the name or the text of any event.
WINDOW_FIELDS = ("id", "category", "start_date_local", "end_date_local")
# What the first check of a day and the cleanup read: enough to know the probe's events.
DAY_FIELDS = ("id", "uid", "external_id", "name", "category")

ATHLETE_PATH = "/athlete/0"
EVENTS_PATH = f"{ATHLETE_PATH}/events"

NO_KEY = (
    "No Intervals.icu API key: set INTERVALS_API_KEY, or give a file that sets it"
    " with --env-file. Nothing was sent."
)
NO_ENV_FILE = "There is no file at the path given with --env-file. Nothing was sent."
UNREADABLE_ENV_FILE = "The file given with --env-file could not be read. Nothing was sent."
NO_ZONE = (
    "The athlete's time zone is not set, or is not one this machine knows,"
    " so the days cannot be worked out."
)

Connect = Callable[[str, bool], IntervalsClient]
Clock = Callable[[], datetime]
Sleep = Callable[[float], None]


# --- the key ---------------------------------------------------------------------------------


class _ProbeKey(BaseSettings):
    """The one setting the probe reads: from the environment, or a file it is given.

    No file is read unless one is named. Every other line of that file is ignored
    and never validated: it may hold a database URL, which the probe must not use.
    """

    model_config = SettingsConfigDict(env_file=None, extra="ignore", hide_input_in_errors=True)

    intervals_api_key: SecretStr | None = None

    @field_validator("intervals_api_key", mode="before")
    @classmethod
    def _empty_means_not_set(cls, value: object) -> object:
        return None if value == "" else value


def read_key(env_file: Path | None) -> SecretStr | None:
    """The API key: the environment wins over the file, and no file is read unless named."""
    if env_file is None:
        return _ProbeKey().intervals_api_key
    return _ProbeKey(_env_file=env_file).intervals_api_key


def connect_to_intervals(api_key: str, allow_writes: bool) -> IntervalsClient:
    """The real client, built here and nowhere else in the probe.

    The one place in the application where a client may write without the
    application's own setting (ALLOW_INTERVALS_WRITES), which the probe never reads:
    it writes only when --send was given, after the athlete's go-ahead for that run.
    """
    return IntervalsClient(api_key, allow_writes=allow_writes)


def _now() -> datetime:
    return datetime.now(UTC)


# --- the day ---------------------------------------------------------------------------------


def today_of(timezone: str | None, now: datetime) -> date | None:
    """Today in the athlete's zone; None without a zone or with one Python does not know."""
    if not timezone:
        return None
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError, ValueError:
        return None
    return now.astimezone(zone).date()


def window_of(today: date) -> tuple[date, date]:
    return today + timedelta(days=WINDOW_FIRST_DAY), today + timedelta(days=WINDOW_LAST_DAY)


def days_of(event: Event) -> tuple[date, date] | None:
    """The first and last local days an event covers, both included; None without a start."""
    if event.start_date_local is None:
        return None
    start = event.start_date_local.date()
    end = event.end_date_local.date() if event.end_date_local is not None else start
    return start, max(start, end)


# --- the two test events ---------------------------------------------------------------------


@dataclass(frozen=True)
class Version:
    """What one of the probe's events says: made up, nothing personal."""

    name: str
    minutes: tuple[int, int, int]
    hour: int
    indoor: bool

    @property
    def seconds(self) -> int:
        return 60 * sum(self.minutes)

    @property
    def description(self) -> str:
        warm, work, cool = self.minutes
        return f"{FIRST_LINE}\n\n- {warm}m 50-60%\n- {work}m 70-75%\n- {cool}m 50-60%"

    def start(self, day: date) -> datetime:
        return datetime.combine(day, wall_clock(self.hour))


FIRST = Version(f"{MARKER} (safe to delete)", (10, 5, 5), 6, True)
CHANGES = (
    Version(f"{MARKER}, change 1 (safe to delete)", (10, 10, 5), 7, False),
    Version(f"{MARKER}, change 2 (safe to delete)", (15, 10, 5), 7, False),
    Version(f"{MARKER}, change 3 (safe to delete)", (15, 10, 10), 7, False),
)
SECOND = Version(f"{MARKER}, second event (safe to delete)", (10, 5, 5), 8, True)


@dataclass(frozen=True)
class ProbeIds:
    """The ids the probe sends for one day and attempt, in the shape the application will."""

    first_external_id: str
    second_external_id: str
    second_uid: str


def probe_ids(day: date, attempt: int) -> ProbeIds:
    def derive(role: str) -> str:
        return str(uuid.uuid5(NAMESPACE, f"{day.isoformat()}/attempt-{attempt}/{role}"))

    return ProbeIds(derive("first-external-id"), derive("second-external-id"), derive("second-uid"))


def every_probe_id(day: date) -> frozenset[str]:
    """Every external_id and uid the probe would send on this day, whatever the attempt."""
    ids: set[str] = set()
    for attempt in ATTEMPTS:
        made = probe_ids(day, attempt)
        ids.update((made.first_external_id, made.second_external_id, made.second_uid))
    return frozenset(ids)


def is_probes(event: Event, *, day_ids: frozenset[str], answered: Iterable[int] = ()) -> bool:
    """True when the event is one of the probe's, by any of three ways.

    Its id came from an answer of this run; or its external_id or uid is one the
    probe makes for the day; or it is a workout whose name begins with the marker.
    A write that was cut may have landed with no answer, and a server may drop the
    external_id, so each way counts on its own.
    """
    return (
        event.id in set(answered)
        or (event.external_id is not None and event.external_id in day_ids)
        or (event.uid is not None and event.uid in day_ids)
        or (event.category == "WORKOUT" and (event.name or "").startswith(MARKER))
    )


def _event(version: Version, day: date, *, external_id: str, uid: str | None = None) -> EventToSend:
    return EventToSend(
        start_date_local=version.start(day),
        type="Ride",
        name=version.name,
        description=version.description,
        indoor=version.indoor,
        external_id=external_id,
        uid=uid,
    )


# --- the steps of a run, and the requests they send ------------------------------------------


class Placeholder(Enum):
    """A value a run learns from an earlier answer; the preview shows what it will be."""

    FIRST_UID = "<the uid the server gave in step 1>"
    FIRST_ID = "<the id the server gave in step 1>"
    SECOND_ID = "<the id the server gave in step 7>"


Known = Mapping[Placeholder, str | int]

Call = Literal["upsert", "update", "delete_by_external_id", "delete_by_id"]


@dataclass(frozen=True)
class Step:
    number: int
    title: str
    call: Call
    event: EventToSend | None = None
    version: Version | None = None
    match: Literal["external_id", "uid"] = "external_id"
    # The uid the event is sent with, when it comes from an earlier answer.
    uid: Placeholder | None = None
    # The event id of an update's path or of a delete by id.
    event_id: Placeholder | None = None
    external_id: str | None = None


def plan(day: date, attempt: int) -> tuple[Step, ...]:
    """The ten writes of a run, in order. The preview and the run both use these."""
    ids = probe_ids(day, attempt)
    created = _event(FIRST, day, external_id=ids.first_external_id)
    second = _event(SECOND, day, external_id=ids.second_external_id, uid=ids.second_uid)
    change_1, change_2, change_3 = (
        _event(version, day, external_id=ids.first_external_id) for version in CHANGES
    )
    return (
        Step(1, "create the first event, matched on external_id", "upsert", created, FIRST),
        Step(2, "the same again", "upsert", created, FIRST),
        Step(3, "the same again", "upsert", created, FIRST),
        Step(4, "change 1, matched on external_id", "upsert", change_1, CHANGES[0]),
        Step(
            5,
            "change 2, matched on the uid the server gave in step 1",
            "upsert",
            change_2,
            CHANGES[1],
            match="uid",
            uid=Placeholder.FIRST_UID,
        ),
        Step(
            6,
            "change 3, by the event's own id",
            "update",
            change_3,
            CHANGES[2],
            event_id=Placeholder.FIRST_ID,
        ),
        Step(
            7,
            "create the second event with a uid of ours, matched on uid",
            "upsert",
            second,
            SECOND,
            match="uid",
        ),
        Step(8, "the same again", "upsert", second, SECOND, match="uid"),
        Step(
            9,
            "delete the first by external_id",
            "delete_by_external_id",
            external_id=ids.first_external_id,
        ),
        Step(
            10,
            "delete the second by its own id",
            "delete_by_id",
            event_id=Placeholder.SECOND_ID,
        ),
    )


def _token(placeholder: Placeholder) -> str:
    return f"@@{placeholder.name}@@"


def _value(placeholder: Placeholder, known: Known | None) -> str | int:
    """What a run sends for the placeholder; in a preview, a token shown as the placeholder."""
    return _token(placeholder) if known is None else known[placeholder]


def event_of(step: Step, known: Known | None) -> EventToSend:
    """The event the step sends, with the uid it learnt from an earlier answer."""
    if step.event is None:
        raise ValueError(f"step {step.number} sends no event")
    if step.uid is None:
        return step.event
    uid = _value(step.uid, known)
    return step.event.model_copy(update={"uid": str(uid)})


@dataclass(frozen=True)
class PlannedRequest:
    """What the client sends for a step: method, path and query under the base URL, body."""

    method: str
    path: str
    query: tuple[tuple[str, str], ...]
    body: Any

    def shown(self) -> tuple[str, str]:
        """The request line and the body, complete, with placeholders as they will be filled."""
        line = f"{self.method} {self.path}"
        if self.query:
            line += "?" + "&".join(f"{name}={value}" for name, value in self.query)
        body = json.dumps(self.body, ensure_ascii=False)
        for placeholder in Placeholder:
            line = line.replace(_token(placeholder), placeholder.value)
            body = body.replace(f'"{_token(placeholder)}"', placeholder.value)
        return line, body


def request_of(step: Step, known: Known | None) -> PlannedRequest:
    """The request the client builds for the step: the same events, matched the same way.

    A test holds this to what the stand-in received in a run, one for one.
    """
    if step.call == "upsert":
        flags = (
            ("upsert", "true" if step.match == "external_id" else "false"),
            ("upsertOnUid", "true" if step.match == "uid" else "false"),
            ("updatePlanApplied", "false"),
        )
        return PlannedRequest(
            "POST", f"{EVENTS_PATH}/bulk", flags, [event_of(step, known).to_payload()]
        )
    if step.call == "update":
        return PlannedRequest(
            "PUT",
            f"{EVENTS_PATH}/{_value(_event_id(step), known)}",
            (),
            event_of(step, known).to_payload(),
        )
    if step.call == "delete_by_external_id":
        return PlannedRequest(
            "PUT", f"{EVENTS_PATH}/bulk-delete", (), [{"external_id": step.external_id}]
        )
    return PlannedRequest(
        "PUT", f"{EVENTS_PATH}/bulk-delete", (), [{"id": _value(_event_id(step), known)}]
    )


def _event_id(step: Step) -> Placeholder:
    if step.event_id is None:
        raise ValueError(f"step {step.number} names no event")
    return step.event_id


# --- printing --------------------------------------------------------------------------------


class _Out:
    def __init__(self, stream: TextIO) -> None:
        self._stream = stream

    def __call__(self, line: str) -> None:
        print(line, file=self._stream, flush=True)


class _Asker:
    """Every request goes through here: it waits half a second before all but the first."""

    def __init__(self, sleep: Sleep) -> None:
        self._sleep = sleep
        self._asked = 0

    def __call__[T](self, request: Callable[[], T]) -> T:
        if self._asked:
            self._sleep(WAIT_SECONDS)
        self._asked += 1
        return request()


def _tally(values: Iterable[str | None]) -> str:
    counts = Counter(str(value) for value in values)
    return ", ".join(f"{name} {count}" for name, count in sorted(counts.items())) or "none"


def _read_query(day: date, fields: Sequence[str] = ()) -> str:
    query = f"GET {EVENTS_PATH}?oldest={day}&newest={day}"
    return f"{query}&fields={','.join(fields)}" if fields else query


# --- the preview -----------------------------------------------------------------------------


def preview(client: IntervalsClient, *, now: Clock, ask: _Asker, say: _Out, attempt: int) -> int:
    say("Preview: nothing is written to the calendar.")
    try:
        athlete = ask(client.get_athlete)
    except IntervalsError as error:
        say(f"Could not read the athlete: {error}.")
        return 1
    today = today_of(athlete.timezone, now())
    if today is None:
        say(NO_ZONE)
        return 1
    say(f"Time zone {athlete.timezone}: today there is {today}.")

    oldest = today - timedelta(days=LOOK_BACK_DAYS)
    newest = today + timedelta(days=LOOK_AHEAD_DAYS)
    try:
        events = ask(lambda: client.list_events(oldest=oldest, newest=newest))
    except IntervalsUnexpectedResponse as error:
        say(f"The events from {oldest} to {newest} could not be read: {error}")
        say("A run could not read the day either, so none is offered.")
        return 1
    except IntervalsError as error:
        say(f"Could not read the events from {oldest} to {newest}: {error}.")
        return 1
    say(f"Events from {oldest} to {newest}: {len(events)}, all read.")
    say(f"  per category: {_tally(event.category for event in events)}")
    fields = sorted({name for event in events for name in event.raw})
    say(f"  fields seen: {', '.join(fields) or 'none'}")

    first, last = window_of(today)
    try:
        in_window = ask(lambda: client.list_events(oldest=first, newest=last, fields=WINDOW_FIELDS))
    except IntervalsError as error:
        say(f"Could not read the window from {first} to {last}: {error}.")
        return 1
    taken: set[date] = set()
    for event in in_window:
        covered = days_of(event)
        if covered is None:
            say("An event of the window has no start that can be read, so no day can be chosen.")
            return 1
        start, end = max(covered[0], first), min(covered[1], last)
        taken.update(start + timedelta(days=n) for n in range((end - start).days + 1))
    length = (last - first).days + 1
    say(f"Window from {first} to {last}: {len(taken)} of its {length} days hold an event.")
    days = (first + timedelta(days=n) for n in range(length))
    free = next((day for day in days if day not in taken), None)
    if free is None:
        say("Every day of the window holds an event, so no day can be chosen.")
        return 1
    say(f"Day chosen: {free}, the first day of the window that holds no event.")
    show_requests(say, free, attempt)
    say("To send it, only after the athlete's go-ahead for this run:")
    command = f"  {COMMAND} --send --day {free}"
    say(command if attempt == 1 else f"{command} --attempt {attempt}")
    return 0


def show_requests(say: _Out, day: date, attempt: int) -> None:
    """Every request a run on the day sends, in order, from the steps the run sends."""
    read = _read_query(day)
    read_five = _read_query(day, DAY_FIELDS)
    say(
        f"A run on {day}, attempt {attempt}, sends these requests in this order;"
        f" paths are under {BASE_URL}."
    )
    say("Before it writes:")
    say(f"  GET {ATHLETE_PATH}")
    say(f"  {read_five}")
    say("  It writes only when this read finds no event at all on the day.")
    say(f"Ten writes, each followed by {read}:")
    for step in plan(day, attempt):
        line, body = request_of(step, None).shown()
        say(f"  Step {step.number}, {step.title}:")
        say(f"    {line}")
        say(f"    {body}")
    say(
        "Steps left out: 3 and 4 when step 2 left more than one event on the day;"
        " 5 when the server gave no uid in step 1; 8 when step 7 did not keep our uid."
    )
    say("When a step fails, nothing more is asked, and the cleanup runs.")
    say("The cleanup always runs: after the last step, after a failure, after Ctrl-C.")
    say(f"  {read_five}")
    say("  when that finds events of the probe's:")
    say(f"    PUT {EVENTS_PATH}/bulk-delete")
    say('    [{"id": <the id of an event of the probe\'s on the day>}, one entry for each]')
    say(f"    {read_five}")
    say("  when that still finds events of the probe's, for each of them:")
    say(f"    DELETE {EVENTS_PATH}/<the id of an event of the probe's on the day>")
    say("  and then:")
    say(f"    {read_five}")
    say(
        "  A read of the cleanup that fails is tried up to three times. When the day cannot"
        " be read, the events whose ids came from answers of the run are deleted in the"
        " same two ways all the same."
    )
    say(
        "An event is the probe's when its id came from an answer of the run, when its"
        " external_id or uid is one the probe makes for that day, or when it is a WORKOUT"
        f' whose name begins with "{MARKER}". Nothing else is changed or deleted.'
    )
    say("Every request but the first waits half a second.")


# --- the command line ------------------------------------------------------------------------


def _attempt(text: str) -> int:
    if not text.isdigit() or int(text) not in ATTEMPTS:
        raise argparse.ArgumentTypeError("a whole number from 1 to 99")
    return int(text)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.publishing.probe",
        description="The probe of spec 14.2. Without --send it only reads.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    parser.add_argument(
        "--attempt", type=_attempt, default=1, help="1 to 99: another set of ids for the day"
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: Connect | None = None,
    clock: Clock = _now,
    sleep: Sleep = time.sleep,
    out: TextIO | None = None,
) -> int:
    say = _Out(out if out is not None else sys.stdout)
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    env_file: Path | None = args.env_file
    if env_file is not None and not env_file.is_file():
        say(NO_ENV_FILE)
        return 1
    try:
        key = read_key(env_file)
    except OSError, ValueError:
        # Said in a sentence of our own: the error could hold a line of the file.
        say(UNREADABLE_ENV_FILE)
        return 1
    if key is None:
        say(NO_KEY)
        return 1
    make = connect if connect is not None else connect_to_intervals
    with make(key.get_secret_value(), False) as client:
        return preview(client, now=clock, ask=_Asker(sleep), say=say, attempt=args.attempt)


if __name__ == "__main__":
    raise SystemExit(main())
