"""The probe of spec 14.2: what Intervals.icu does with events written with a personal key.

    uv run python -m app.publishing.probe [--env-file PATH] [--attempt N]
    uv run python -m app.publishing.probe --send --day YYYY-MM-DD [--env-file PATH] [--attempt N]
    uv run python -m app.publishing.probe --clean --day YYYY-MM-DD [--env-file PATH]
    uv run python -m app.publishing.probe --clean --send --day YYYY-MM-DD [--env-file PATH]

The API's description says that matching an update or a delete on `external_id`
works only for events "created by the same OAuth application", and a personal API
key belongs to no application. The probe settles that, and what was read with it
(spec 14.2, "How it is tried", point 4), with two made-up test events on one day
from 60 to 90 days ahead.

Without --send it only previews: it reads the athlete and the calendar with a
client that cannot write, chooses the day, and prints every request a run would
send. With --send it runs on the day given, and only on a day in the window that
holds no event: ten writes at most, a read of the day after each, a verdict per
question, and a cleanup that always runs and deletes only the probe's events.
--clean looks for what of the probe's is left on any day; with --send it deletes
that, and nothing else.

A run writes on the athlete's own calendar, and so does --clean --send. Either is
run by hand, and only after the athlete has seen what it will send and said yes for
that run; a new run needs a new yes. Nothing is written without --send.

It needs INTERVALS_API_KEY, from the environment or from the file named with
--env-file (the environment wins); no other file is read, and no other setting
and no database is touched. It prints counts, field names, days, yes and no, and
its own made-up events, never a name, a text, an id or a time of the athlete's,
so the output can be pasted into a chat.
"""

import argparse
import json
import re
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as wall_clock
from enum import Enum
from functools import partial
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
    RateLimitStatus,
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


def key_from(env_file: Path | None, say: Callable[[str], None]) -> SecretStr | None:
    """The API key, or None after saying in a sentence of our own why there is none.

    The probe and the look at the calendar (`app.publishing.look`) both read their
    key here, so the two say the same and read nothing else.
    """
    if env_file is not None and not env_file.is_file():
        say(NO_ENV_FILE)
        return None
    try:
        key = read_key(env_file)
    except OSError, ValueError:
        # Said in a sentence of our own: the error could hold a line of the file.
        say(UNREADABLE_ENV_FILE)
        return None
    if key is None:
        say(NO_KEY)
    return key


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
        say(f"Could not read the athlete: {_sentence(error)}.")
        return 1
    today = today_of(athlete.timezone, now())
    if today is None:
        say(NO_ZONE)
        return 1
    say(f"Time zone {athlete.timezone}: today there is {today}.")
    free = choose_day(client, ask=ask, say=say, today=today)
    if free is None:
        return 1
    show_requests(say, free, attempt)
    say("To send it, only after the athlete's go-ahead for this run:")
    command = f"  {COMMAND} --send --day {free}"
    say(command if attempt == 1 else f"{command} --attempt {attempt}")
    return 0


def choose_day(client: IntervalsClient, *, ask: _Asker, say: _Out, today: date) -> date | None:
    """The first day of the window that holds no event, after reading the 120 days around
    today whole; None after saying why when none can be chosen. The probe of race legs
    (`app.publishing.race_probe`) chooses its day here too."""
    oldest = today - timedelta(days=LOOK_BACK_DAYS)
    newest = today + timedelta(days=LOOK_AHEAD_DAYS)
    try:
        events = ask(lambda: client.list_events(oldest=oldest, newest=newest))
    except IntervalsUnexpectedResponse as error:
        say(f"The events from {oldest} to {newest} could not be read: {_sentence(error)}")
        say("A run could not read the day either, so none is offered.")
        return None
    except IntervalsError as error:
        say(f"Could not read the events from {oldest} to {newest}: {_sentence(error)}.")
        return None
    say(f"Events from {oldest} to {newest}: {len(events)}, all read.")
    say(f"  per category: {_tally(event.category for event in events)}")
    fields = sorted({name for event in events for name in event.raw})
    say(f"  fields seen: {', '.join(fields) or 'none'}")

    first, last = window_of(today)
    try:
        in_window = ask(lambda: client.list_events(oldest=first, newest=last, fields=WINDOW_FIELDS))
    except IntervalsError as error:
        say(f"Could not read the window from {first} to {last}: {_sentence(error)}.")
        return None
    taken: set[date] = set()
    for event in in_window:
        covered = days_of(event)
        if covered is None:
            say("An event of the window has no start that can be read, so no day can be chosen.")
            return None
        start, end = max(covered[0], first), min(covered[1], last)
        taken.update(start + timedelta(days=n) for n in range((end - start).days + 1))
    length = (last - first).days + 1
    say(f"Window from {first} to {last}: {len(taken)} of its {length} days hold an event.")
    days = (first + timedelta(days=n) for n in range(length))
    free = next((day for day in days if day not in taken), None)
    if free is None:
        say("Every day of the window holds an event, so no day can be chosen.")
        return None
    say(f"Day chosen: {free}, the first day of the window that holds no event.")
    return free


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
        "  An event that an answer named and that no read of the day showed is deleted by id"
        " in the same two ways all the same, and the run then ends saying that this cannot"
        " be confirmed from the day."
    )
    say(
        "An event is the probe's when its id came from an answer of the run, when its"
        " external_id or uid is one the probe makes for that day, or when it is a WORKOUT"
        f' whose name begins with "{MARKER}". Nothing else is changed or deleted.'
    )
    say("Every request but the first waits half a second.")


# --- the day of a run or of --clean, and the cleanup -----------------------------------------

NOTHING_WRITTEN = "Nothing was written to the calendar."
DAY_MISMATCH = "the day does not hold what the answer said"


class _StepFailed(Exception):
    """A step that did not go as expected; the sentence holds nothing of the athlete's."""


def _sentence(error: Exception) -> str:
    """What to say about an error: the client's own sentence, or only the error's kind.

    The client's errors hold a method, a path and a status, never a body; but the path
    of an update or a delete of one event holds that event's id, which is not printed.
    Any other error is named by its class alone, since its message could hold anything.
    """
    if isinstance(error, IntervalsError | _StepFailed):
        return _without_event_ids(str(error))
    return f"an unexpected error ({type(error).__name__})"


def _without_event_ids(sentence: str) -> str:
    return re.sub(r"/events/[0-9]+", "/events/<its id>", sentence)


def _yes(value: bool | None) -> str:
    return "not tried" if value is None else "yes" if value else "no"


def _count(count: int) -> str:
    return f"{count} event" if count == 1 else f"{count} events"


def _of_the_probes(count: int) -> str:
    return "no event of the probe's" if count == 0 else f"{_count(count)} of the probe's"


def _by_id(events: Iterable[Event], event_id: int | None) -> Event | None:
    return next((event for event in events if event.id == event_id), None)


class _OnTheDay:
    """What a run and --clean share: the day, the probe's ids for it, and the cleanup.

    The probe of race legs (`app.publishing.race_probe`) shares it too, with its own
    command and its own ids added.
    """

    # The command its sentences name.
    command = COMMAND

    def __init__(self, client: IntervalsClient, *, ask: _Asker, say: _Out, day: date) -> None:
        self.client = client
        self.ask = ask
        self.say = say
        self.day = day
        self.day_ids = self.ids_of(day)
        # The ids of events that answers of this run named.
        self.answered: set[int] = set()
        # For when the day can no longer be read: how many events of the probe's the
        # last read that worked found, and how many writes that can create one were
        # sent since. Their sum is the most that can be left.
        self.seen_at_last_read = 0
        self.creations_since = 0
        # The ids any read of the day showed: an id an answer named that is not among
        # them is an event that cannot be confirmed from the day.
        self.shown: set[int] = set()
        # What the cleanup's deletes by id said, for the sentence on such events.
        self.bulk_said = ""
        self.one_by_one_said = ""

    def ids_of(self, day: date) -> frozenset[str]:
        """Every external_id and uid of the probe's on the day."""
        return every_probe_id(day)

    def recognisably_probes(self, event: Event) -> bool:
        """The probe's by what the event itself carries, not by an id an answer named."""
        return is_probes(event, day_ids=self.day_ids)

    @property
    def never_shown(self) -> list[int]:
        """The ids answers named (all the probe's) that no read of the day has shown."""
        return sorted(self.answered - self.shown)

    def probes(self, events: Iterable[Event]) -> list[Event]:
        return [
            event
            for event in events
            if is_probes(event, day_ids=self.day_ids, answered=self.answered)
        ]

    def saw(self, events: list[Event]) -> None:
        self.seen_at_last_read = len(self.probes(events))
        self.creations_since = 0
        self.shown.update(event.id for event in events)

    def read_five(self) -> list[Event]:
        """The day, with only the fields that tell the probe's events: no text is fetched."""
        events = self.ask(
            lambda: self.client.list_events(oldest=self.day, newest=self.day, fields=DAY_FIELDS)
        )
        self.saw(events)
        return events

    def cleanup_read(self) -> list[Event] | None:
        """The day, tried up to three times; None when no read worked."""
        for _ in range(CLEANUP_READ_TRIES):
            try:
                return self.read_five()
            except Exception as error:
                self.say(f"Cleanup: a read of the day failed: {_sentence(error)}.")
        return None

    def cleanup(self) -> list[Event] | None:
        """Delete every event of the probe's on the day; the last read, or None if not read.

        Nothing that is not the probe's is ever deleted. An error from a delete does
        not stop it: the last read decides.
        """
        try:
            return self.delete_leftovers(self.cleanup_read())
        except KeyboardInterrupt:
            self.say("Cleanup: stopped by Ctrl-C.")
            return None

    def delete_leftovers(self, found: list[Event] | None) -> list[Event] | None:
        if found is None:
            # The day cannot be read: the events whose ids answers named are deleted
            # all the same, and the verdict will say that it is not known what is left.
            targets = sorted(self.answered)
            if not targets:
                self.say(
                    "Cleanup: the day could not be read, and no answer named an event,"
                    " so nothing is deleted."
                )
                return None
            head = (
                f"Cleanup: the day could not be read; deleting by id the {_count(len(targets))}"
                " whose id came from an answer of the run: "
            )
        else:
            shown = [event.id for event in self.probes(found)]
            # An event an answer named that no read showed is deleted by id all the same:
            # it exists, the server said so, wherever it is.
            unseen = self.never_shown
            targets = sorted({*shown, *unseen})
            if not targets:
                self.say("Cleanup: the day holds no event of the probe's, so nothing is deleted.")
                return found
            head = f"Cleanup: the day holds {_of_the_probes(len(shown))}"
            if unseen:
                head += (
                    f", and {_count(len(unseen))} that an answer named"
                    f" {'was' if len(unseen) == 1 else 'were'} never shown in a read of the day"
                )
            head += "; deleting them by id, "
        try:
            deleted = self.ask(lambda: self.client.delete_events_by_id(targets))
            self.say(f"{head}the server says {deleted} deleted.")
            self.bulk_said = f"the server said {deleted} deleted of the {len(targets)} asked"
        except Exception as error:
            self.say(f"{head}which failed: {_sentence(error)}.")
            self.bulk_said = f"the delete by id failed: {_sentence(error)}"

        found = self.read_again()
        if found is None:
            remaining = targets
        else:
            remaining = sorted({*(event.id for event in self.probes(found)), *self.never_shown})
        if not remaining:
            return found
        refused = 0
        for event_id in remaining:
            try:
                self.ask(partial(self.client.delete_event, event_id))
            except Exception:
                # It does not stop the cleanup: the last read decides.
                refused += 1
        accepted = len(remaining) - refused
        self.say(f"Cleanup: deleting them one by one: {accepted} of {len(remaining)} accepted.")
        self.one_by_one_said = f"one by one, {accepted} of {len(remaining)} accepted"
        return self.read_again()

    def read_again(self) -> list[Event] | None:
        found = self.cleanup_read()
        if found is not None:
            self.say(
                f"Cleanup: read again, the day holds {_of_the_probes(len(self.probes(found)))}."
            )
        return found

    def check_day(self, now: Clock) -> int | None:
        """The checks before a first write: the athlete's zone, the day in the window, and
        the day holding no event; an exit status when the run is refused."""
        try:
            athlete = self.ask(self.client.get_athlete)
        except IntervalsError as error:
            return self.refuse(f"Could not read the athlete: {_sentence(error)}.")
        today = today_of(athlete.timezone, now())
        if today is None:
            return self.refuse(NO_ZONE)
        first, last = window_of(today)
        self.say(
            f"Time zone {athlete.timezone}: today there is {today}; the window is {first}"
            f" to {last}."
        )
        if not first <= self.day <= last:
            return self.refuse(f"{self.day} is not in the window from {first} to {last}.")
        try:
            found = self.read_five()
        except IntervalsError as error:
            return self.refuse(f"Could not read the day: {_sentence(error)}.")
        if not found:
            self.say("The day holds no event, so the run begins.")
            return None
        self.say(
            f"The day holds {_count(len(found))}, so nothing is written: a run writes only on"
            " a day that holds none."
        )
        leftovers = len(self.probes(found))
        if not leftovers:
            return self.refuse(None)
        self.say(
            f"{leftovers} of them {'is' if leftovers == 1 else 'are'} the probe's, left by an"
            f" earlier run. To look: {self.command} --clean --day {self.day}"
        )
        self.say(NOTHING_WRITTEN)
        return 3

    def refuse(self, sentence: str | None) -> int:
        if sentence is not None:
            self.say(sentence)
        self.say(NOTHING_WRITTEN)
        return 1

    def verdict(self, found: list[Event] | None, *, completed: bool, empty: str) -> int:
        """The last line: what is on the day now, and the exit status that goes with it.

        An event an answer named that no read of the day ever showed cannot be
        confirmed gone from the day: it has a sentence of its own, before the others,
        and the day is then never said to be as before.
        """
        unseen = len(self.never_shown)
        if found is None:
            self.unconfirmed(unseen)
            most = self.seen_at_last_read + self.creations_since
            self.say(
                f"Could not read the day {self.day}, so it is not known whether anything is"
                f' left: at most {_count(most)} named "{MARKER} ..." may be on it.'
                f" To look: {self.command} --clean --day {self.day}"
            )
            return 3
        left = self.probes(found)
        others = len(found) - len(left)
        untouched = (
            f"the {_count(others)} on it that {'is' if others == 1 else 'are'} not the"
            f" probe's {'was' if others == 1 else 'were'} not touched"
        )
        if left or unseen:
            if others:
                self.say(f"On {self.day}, {untouched}.")
            self.unconfirmed(unseen)
            if left:
                self.say(
                    f"Could not delete {len(left)} of its events on {self.day}. They are named"
                    f' "{MARKER} ...": delete them on the Intervals.icu calendar, or, after a'
                    f" new go-ahead, run: {self.command} --clean --send --day {self.day}"
                )
            return 3
        if others:
            self.say(f"Nothing of the probe's is left on {self.day}; {untouched}.")
        else:
            self.say(empty)
        return 0 if completed else 1

    def unconfirmed(self, count: int) -> None:
        """The sentence on events an answer named that no read of the day showed."""
        if not count:
            return
        one = count == 1
        it, was, is_ = ("It", "was", "is") if one else ("They", "were", "are")
        said = "; ".join(part for part in (self.bulk_said, self.one_by_one_said) if part)
        deleted = (
            f"{it} {was} deleted by id: {said}. That cannot be confirmed from the day."
            if said
            else f"{it} {was} not deleted."
        )
        self.say(
            f"{_count(count)} that an answer named never showed in a read of the day"
            f" {self.day}. {deleted} {it} {is_} named"
            f' "{MARKER} ...": look at the Intervals.icu calendar around {self.day}.'
        )


# --- a run -----------------------------------------------------------------------------------


class _Run(_OnTheDay):
    """Ten writes at most on a day that holds no event, a verdict per question, a cleanup."""

    def __init__(
        self,
        client: IntervalsClient,
        *,
        ask: _Asker,
        say: _Out,
        now: Clock,
        day: date,
        attempt: int,
    ) -> None:
        super().__init__(client, ask=ask, say=say, day=day)
        self.now = now
        self.attempt = attempt
        self.ids = probe_ids(day, attempt)
        self.steps = plan(day, attempt)
        self.step = 0
        self.first_id: int | None = None
        self.first_uid: str | None = None
        self.second_id: int | None = None
        # The ids of the first event and of every copy of it that a step made.
        self.first_ids: set[int] = set()
        # Events on the day at the last read.
        self.count = 0
        # What was found, question by question; None is not tried.
        self.update_matches: list[bool] = []
        self.copies_after_step_2 = False
        self.external_id_delete: bool | None = None
        self.server_uid_matches: bool | None = None
        self.our_uid_kept: bool | None = None
        self.our_uid_matches: bool | None = None
        self.update_by_id: bool | None = None
        self.delete_by_id: bool | None = None
        self.external_id_kept: bool | None = None
        self.indoor_kept: bool | None = None
        self.indoor_follows: bool | None = None
        self.duration_and_load: bool | None = None
        self.duration_ours: bool | None = None
        self.write_answered = False
        self.limits: RateLimitStatus | None = None

    @property
    def known(self) -> dict[Placeholder, str | int]:
        known: dict[Placeholder, str | int] = {}
        if self.first_uid is not None:
            known[Placeholder.FIRST_UID] = self.first_uid
        if self.first_id is not None:
            known[Placeholder.FIRST_ID] = self.first_id
        if self.second_id is not None:
            known[Placeholder.SECOND_ID] = self.second_id
        return known

    def run(self) -> int:
        try:
            refused = self.check()
        except KeyboardInterrupt:
            self.say("Stopped by Ctrl-C before the first write.")
            self.say(NOTHING_WRITTEN)
            return 1
        if refused is not None:
            return refused
        completed = False
        try:
            completed = self.take_steps()
        except KeyboardInterrupt:
            self.say(f"Stopped by Ctrl-C during step {self.step}. Nothing more is asked.")
        finally:
            # Whatever happened, the cleanup runs; an exception other than Ctrl-C goes
            # on after it.
            try:
                self.show_verdicts()
            finally:
                found = self.cleanup()
        return self.verdict(
            found,
            completed=completed,
            empty=f"The day {self.day} holds no event, as before the run.",
        )

    def check(self) -> int | None:
        """Everything before the first write; an exit status when the run is refused."""
        self.say(
            f"Run on {self.day}, attempt {self.attempt}: two test events are written on that"
            " day and deleted again."
        )
        return self.check_day(self.now)

    def take_steps(self) -> bool:
        """The steps in order; False when one failed, and then nothing more is asked."""
        for step in self.steps:
            self.step = step.number
            reason = self.reason_to_leave_out(step)
            if reason is not None:
                self.say(f"Step {step.number}, {step.title}: not tried, because {reason}.")
                continue
            try:
                self.take(step)
            except Exception as error:
                self.say(f"Step {step.number} failed: {_sentence(error)}. Nothing more is asked.")
                return False
        return True

    def reason_to_leave_out(self, step: Step) -> str | None:
        if step.number in (3, 4) and self.copies_after_step_2:
            # external_id does not match: a third copy would teach nothing.
            return "step 2 left more than one event on the day"
        if step.uid is not None and self.first_uid is None:
            return "the server gave no uid in step 1"
        if step.number == 8 and self.our_uid_kept is False:
            return "step 7 did not keep our uid"
        return None

    def write[T](self, request: Callable[[], T]) -> T:
        """One write; whether its answer carried the rate-limit headers is noted."""
        self.client.rate_limit = None
        try:
            answer = self.ask(request)
        finally:
            if self.client.rate_limit is not None:
                self.limits = self.client.rate_limit
        self.write_answered = True
        return answer

    def read_after(self) -> list[Event]:
        """The day after a write, whole, to see what arrived; it fails the step if it fails."""
        try:
            events = self.ask(lambda: self.client.list_events(oldest=self.day, newest=self.day))
        except Exception as error:
            raise _StepFailed(f"the read of the day after it failed: {_sentence(error)}") from None
        self.saw(events)
        return events

    def take(self, step: Step) -> None:
        """Send the step's write, as `request_of` shows it, then read the day and judge."""
        known = self.known
        if step.call == "upsert":
            event = event_of(step, known)
            # Counted before it is sent: a write that fails may still have landed.
            self.creations_since += 1
            answer = self.write(lambda: self.client.upsert_events([event], match=step.match))
            if len(answer) != 1:
                raise _StepFailed("the answer did not hold exactly one event")
            self.after_upsert(step, answer[0])
        elif step.call == "update":
            event = event_of(step, known)
            event_id = int(known[_event_id(step)])
            self.after_update(step, self.write(lambda: self.client.update_event(event_id, event)))
        elif step.call == "delete_by_external_id":
            external_ids = [step.external_id or ""]
            deleted = self.write(lambda: self.client.delete_events_by_external_id(external_ids))
            self.after_delete(step, deleted)
        else:
            event_ids = [int(known[_event_id(step)])]
            self.after_delete(step, self.write(lambda: self.client.delete_events_by_id(event_ids)))

    def after_upsert(self, step: Step, answered: Event) -> None:
        # An id from an answer is kept, and may later be deleted, only when the event
        # itself shows it is the probe's: a wrong answer must not lead to a delete.
        if not self.recognisably_probes(answered):
            raise _StepFailed("the answer named an event that is not the probe's")
        self.answered.add(answered.id)
        if step.number <= 5:
            self.first_ids.add(answered.id)
        if step.number == 1:
            self.first_id = answered.id
            self.first_uid = answered.uid or None
            day = self.read_after()
            on_day = _by_id(day, answered.id)
            if on_day is None or len(day) != 1:
                raise _StepFailed(DAY_MISMATCH)
            self.count = 1
            self.report_first(step, answered, on_day)
            return
        if step.number == 7:
            self.second_id = answered.id
            day = self.read_after()
            on_day = _by_id(day, answered.id)
            if on_day is None or len(day) != self.count + 1:
                raise _StepFailed(DAY_MISMATCH)
            self.count = len(day)
            self.our_uid_kept = on_day.uid == self.ids.second_uid
            self.say(
                f"Step 7, {step.title}: the day holds {_count(self.count)};"
                f" our uid kept: {_yes(self.our_uid_kept)}."
            )
            return
        # Steps 2, 3, 4, 5 and 8: the same event again, or a new one.
        same_as = self.second_id if step.number == 8 else self.first_id
        day = self.read_after()
        on_day = _by_id(day, answered.id)
        if on_day is not None and answered.id == same_as and len(day) == self.count:
            same = True
        elif on_day is not None and answered.id != same_as and len(day) == self.count + 1:
            same = False
        else:
            raise _StepFailed(DAY_MISMATCH)
        self.count = len(day)
        what = "external_id" if step.match == "external_id" else "the uid"
        line = f"Step {step.number}, {step.title}: the day holds {_count(self.count)}, " + (
            "the same one" if same else f"a new one: {what} did not match"
        )
        arrived = False
        if same and step.number in (4, 5):
            text, arrived = self.arrival(step, on_day)
            line += f"; {text}"
        self.say(f"{line}.")
        if step.number in (2, 3):
            self.update_matches.append(same)
            self.copies_after_step_2 = self.copies_after_step_2 or not same
        elif step.number == 4:
            self.update_matches.append(same and arrived)
        elif step.number == 5:
            self.server_uid_matches = same and arrived
        else:
            self.our_uid_matches = same

    def after_update(self, step: Step, answered: Event) -> None:
        if answered.id != self.first_id:
            raise _StepFailed("the answer named another event")
        self.answered.add(answered.id)
        day = self.read_after()
        on_day = _by_id(day, self.first_id)
        if on_day is None or len(day) != self.count:
            raise _StepFailed(DAY_MISMATCH)
        text, self.update_by_id = self.arrival(step, on_day)
        self.say(
            f"Step {step.number}, {step.title}: the day holds {_count(self.count)},"
            f" the same one; {text}."
        )

    def after_delete(self, step: Step, deleted: int) -> None:
        day = self.read_after()
        self.count = len(day)
        if step.call == "delete_by_external_id":
            self.external_id_delete = not any(event.id in self.first_ids for event in day)
            gone, which = self.external_id_delete, "first"
        else:
            self.delete_by_id = _by_id(day, self.second_id) is None
            gone, which = self.delete_by_id, "second"
        self.say(
            f"Step {step.number}, {step.title}: the server says {deleted} deleted;"
            f" the {which} is gone from the day: {_yes(gone)}; the day holds"
            f" {_count(self.count)}."
        )

    def arrival(self, step: Step, on_day: Event) -> tuple[str, bool]:
        """What of a change was read back from the day; it arrived when name and hour did."""
        if step.version is None:
            raise ValueError(f"step {step.number} sends no event")
        version = step.version
        name = on_day.name == version.name
        hour = on_day.start_date_local == version.start(self.day)
        indoor = on_day.indoor == version.indoor
        seconds = on_day.moving_time == version.seconds
        if self.indoor_follows is None and self.indoor_kept:
            self.indoor_follows = indoor
        text = (
            f"name arrived: {_yes(name)}; hour arrived: {_yes(hour)};"
            f" indoor arrived: {_yes(indoor)}; {version.seconds} seconds: {_yes(seconds)}"
        )
        return text, name and hour

    def report_first(self, step: Step, answered: Event, on_day: Event) -> None:
        came_back = answered.external_id == self.ids.first_external_id
        self.say(f"Step 1, {step.title}: the day holds 1 event.")
        self.say(f"  the answer carried the fields: {', '.join(sorted(answered.raw))}")
        self.say(f"  external_id came back: {_yes(came_back)}")
        self.say(f"  the server gave a uid: {_yes(self.first_uid is not None)}")
        self.say(f"  oauth_client_id: {'empty' if answered.oauth_client_id is None else 'set'}")
        self.say(f"  indoor kept: {_yes(answered.indoor is True)}")
        if answered.moving_time is None:
            self.say("  a duration came back: no")
        else:
            ours = answered.moving_time == FIRST.seconds
            self.say(
                f"  a duration came back: yes; it is our {FIRST.seconds} seconds: {_yes(ours)}"
            )
        self.say(f"  a load came back: {_yes(answered.training_load is not None)}")
        self.external_id_kept = came_back and on_day.external_id == self.ids.first_external_id
        self.indoor_kept = on_day.indoor is True
        self.duration_and_load = (
            answered.moving_time is not None and answered.training_load is not None
        )
        self.duration_ours = (
            None if answered.moving_time is None else answered.moving_time == FIRST.seconds
        )

    def show_verdicts(self) -> None:
        # Not kept is no; kept, it is whether it followed the first update that ran.
        indoor: bool | None = self.indoor_follows if self.indoor_kept else self.indoor_kept
        if self.limits is not None:
            limits = (
                f"yes, {self.limits.window_remaining} of {self.limits.window_limit} left in this"
                f" 15-minute window, {self.limits.daily_remaining} of {self.limits.daily_limit}"
                " today"
            )
        else:
            limits = "no" if self.write_answered else "not tried"
        found = (
            ("external_id matches for an update", _all(self.update_matches)),
            ("external_id matches for a delete", self.external_id_delete),
            ("the server's uid matches for an update", self.server_uid_matches),
            ("a uid of ours is kept", self.our_uid_kept),
            ("a uid of ours matches", self.our_uid_matches),
            ("update by the event's own id", self.update_by_id),
            ("delete by the event's own id", self.delete_by_id),
            ("external_id is kept and comes back", self.external_id_kept),
            ("indoor is kept and follows an update", indoor),
            ("a write's answer carries the duration and the load", self.duration_and_load),
            ("the duration in a write's answer is ours", self.duration_ours),
        )
        self.say("Verdicts:")
        for question, answer in found:
            self.say(f"  {question}: {_yes(answer)}")
        self.say(f"  a write's answer carried the rate-limit headers: {limits}")


def _all(values: list[bool]) -> bool | None:
    return all(values) if values else None


# --- --clean ---------------------------------------------------------------------------------


class _Clean(_OnTheDay):
    """Look for the probe's leftovers on any day; delete them only with --send."""

    def __init__(
        self, client: IntervalsClient, *, ask: _Asker, say: _Out, day: date, delete: bool
    ) -> None:
        super().__init__(client, ask=ask, say=say, day=day)
        self.delete = delete

    def run(self) -> int:
        if self.delete:
            self.say(f"Clean {self.day}: deletes the probe's events on that day.")
        else:
            self.say(
                f"Clean {self.day}: looks for events of the probe's on that day;"
                " nothing is deleted."
            )
        try:
            found = self.cleanup_read()
        except KeyboardInterrupt:
            found = None
        if found is None:
            self.say(
                f"Could not read the day {self.day}, so it is not known whether anything of"
                " the probe's is on it. Nothing was deleted. To look again:"
                f" {self.command} --clean --day {self.day}"
            )
            return 3
        mine = len(self.probes(found))
        self.say(
            f"The day {self.day} holds {_count(len(found))}; {mine} of them"
            f" {'is' if mine == 1 else 'are'} the probe's."
        )
        if not mine:
            self.say(f"Nothing of the probe's is on {self.day}.")
            return 0
        if not self.delete:
            self.say(
                "Nothing was deleted. To delete them, after a new go-ahead:"
                f" {self.command} --clean --send --day {self.day}"
            )
            return 3
        try:
            left = self.delete_leftovers(found)
        except KeyboardInterrupt:
            self.say("Cleanup: stopped by Ctrl-C.")
            left = None
        return self.verdict(
            left, completed=True, empty=f"Nothing of the probe's is left on {self.day}."
        )


# --- the command line ------------------------------------------------------------------------


def _attempt(text: str) -> int:
    if not text.isdigit() or int(text) not in ATTEMPTS:
        raise argparse.ArgumentTypeError("a whole number from 1 to 99")
    return int(text)


def _day(text: str) -> date:
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return date.fromisoformat(text)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("a day written as YYYY-MM-DD")


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """The command line; a mistyped one raises SystemExit(2) after argparse says why."""
    parser = argparse.ArgumentParser(
        prog="python -m app.publishing.probe",
        description="The probe of spec 14.2. Without --send nothing is written.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    parser.add_argument(
        "--attempt", type=_attempt, help="1 to 99: another set of ids, 1 if left out"
    )
    parser.add_argument(
        "--send",
        action="store_true",
        help="write: only after the athlete's go-ahead for this run",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="look for the probe's leftovers on the day; with --send, delete them",
    )
    parser.add_argument("--day", type=_day, help="the day of a run or of --clean, YYYY-MM-DD")
    args = parser.parse_args(argv)
    if (args.send or args.clean) and args.day is None:
        parser.error("--send and --clean need --day")
    if args.day is not None and not (args.send or args.clean):
        parser.error("--day goes with --send or --clean; a preview chooses the day itself")
    if args.clean and args.attempt is not None:
        parser.error("--clean looks for every attempt; --attempt does not go with it")
    return args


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
        args = _parse(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    key = key_from(args.env_file, say)
    if key is None:
        return 1
    attempt: int = args.attempt or 1
    make = connect if connect is not None else connect_to_intervals
    # The client can write only when --send was given: in a preview not even a bug can.
    writes = bool(args.send)
    with make(key.get_secret_value(), writes) as client:
        ask = _Asker(sleep)
        if args.clean:
            return _Clean(client, ask=ask, say=say, day=args.day, delete=writes).run()
        if args.send:
            run = _Run(client, ask=ask, say=say, now=clock, day=args.day, attempt=attempt)
            return run.run()
        return preview(client, now=clock, ask=ask, say=say, attempt=attempt)


if __name__ == "__main__":
    raise SystemExit(main())
