"""The check for outside edits, against the stand-in calendar (spec 14.4; step 21 of stage 3).

Nothing here reaches Intervals.icu: every client is the stand-in calendar's
(`tests.ingestion.fake_calendar`), which holds made-up events and fails a test
that sends a call the application keeps away from. Sessions are published
through the real publish with a client that may write, as the publisher's own
tests do; then the stand-in's events are changed as the athlete would change
them in Intervals.icu, and the check runs with a client that cannot write.
Every athlete, plan, session, event id and text is made up.

Today is Wednesday 13 January 2027, 12:00 in São Paulo (15:00 UTC): the window
runs from the 13th to 13 + 13 = the 26th, both included.
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import date, datetime, time, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.db.models import Athlete, PlannedSessionDrift, PublishCheck
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.intervals import IntervalsClient, IntervalsUnavailable
from app.publishing.check import Checked, check
from app.publishing.publish import publish
from app.publishing.runs import PublishAlreadyRunning, one_at_a_time
from tests.accounts import whose
from tests.api.made_up_plans import store_plan
from tests.api.test_publish import MADE_AT, MONDAY, NEXT_MONDAY, NOW, SAO_PAULO, THIS_MONDAY, easy
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar, Fault

pytestmark = pytest.mark.db

LATER = NOW + timedelta(hours=2)
LATEST = NOW + timedelta(hours=5)
STALE_HASH = "0" * 64

# The events the publish creates, by day: the 14th, the 19th and the 21st.
EVENT_A = FIRST_EVENT_ID
EVENT_B = FIRST_EVENT_ID + 1
EVENT_C = FIRST_EVENT_ID + 2


@pytest.fixture
def calendar() -> Iterator[FakeCalendar]:
    """The stand-in calendar; at the end, it saw no call the application keeps away from."""
    made = FakeCalendar(timezone=SAO_PAULO)
    yield made
    assert made.violations == [], f"the calendar saw violations: {made.violations}"


class Reader:
    """Hands the check a client of the stand-in that cannot write, and counts them."""

    def __init__(self, calendar: FakeCalendar) -> None:
        self.calendar = calendar
        self.clients = 0

    @contextmanager
    def __call__(self) -> Iterator[IntervalsClient]:
        self.clients += 1
        client = self.calendar.connect()
        try:
            yield client
        finally:
            client.close()


@pytest.fixture
def reader(calendar: FakeCalendar) -> Reader:
    return Reader(calendar)


def writer(calendar: FakeCalendar) -> Callable[[], AbstractContextManager[IntervalsClient]]:
    @contextmanager
    def connect() -> Iterator[IntervalsClient]:
        client = calendar.connect(allow_writes=True)
        try:
            yield client
        finally:
            client.close()

    return connect


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone=SAO_PAULO)
        session.add(athlete)
        session.flush()
        return athlete.id


class Sessions:
    """Three made-up rides in the window and one after it, of three generated weeks."""

    def __init__(self, engine: Engine, athlete_id: uuid.UUID) -> None:
        (self.a,) = store_plan(
            engine,
            athlete_id,
            THIS_MONDAY,
            [easy(date(2027, 1, 14), time(18, 0), 45, "Made-up ride of the 14th")],
            made_at=MADE_AT,
        )
        self.b, self.c = store_plan(
            engine,
            athlete_id,
            MONDAY,
            [
                easy(date(2027, 1, 19), time(7, 0), 30, "Made-up ride of the 19th", "outdoor"),
                easy(date(2027, 1, 21), time(18, 0), 45, "Made-up ride of the 21st"),
            ],
            made_at=MADE_AT,
        )
        (self.after,) = store_plan(
            engine,
            athlete_id,
            NEXT_MONDAY,
            [easy(date(2027, 1, 27), time(18, 0), 30, "Made-up ride of the 27th")],
            made_at=MADE_AT,
        )


@pytest.fixture
def sessions(engine: Engine, athlete_id: uuid.UUID) -> Sessions:
    return Sessions(engine, athlete_id)


@pytest.fixture
def published(engine: Engine, calendar: FakeCalendar, sessions: Sessions) -> Sessions:
    """The sessions published: events 5001 (the 14th), 5002 (the 19th) and 5003 (the 21st)."""
    done = publish(engine, writer(calendar), whose(engine), now=NOW)
    assert (done.created, done.unchanged) == (3, 0)
    return sessions


# --- reading back ----------------------------------------------------------------------------


def drift_rows(engine: Engine) -> dict[uuid.UUID, tuple[Any, ...]]:
    with Session(engine) as session:
        return {
            row.planned_session_id: (
                row.kind,
                row.fields,
                row.remote_hash,
                row.found_at,
                row.answer,
                row.answered_at,
            )
            for row in session.scalars(select(PlannedSessionDrift))
        }


def checked_at(engine: Engine) -> datetime | None:
    with Session(engine) as session:
        return session.scalars(select(PublishCheck.checked_at)).one_or_none()


def five_columns(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [
            (
                row.id,
                row.remote_event_id,
                row.published_hash,
                row.published_at,
                row.remote_seconds,
                row.remote_load,
            )
            for row in session.scalars(select(PlannedSessionRow).order_by(PlannedSessionRow.id))
        ]


def answer(engine: Engine, session_id: uuid.UUID, given: str, at: datetime) -> None:
    """The athlete's answer, written as the route of piece 3 will write it."""
    with Session(engine) as session, session.begin():
        row = session.get_one(PlannedSessionDrift, session_id)
        row.answer = given
        row.answered_at = at


def sha256(written: str) -> str:
    return hashlib.sha256(written.encode("utf-8")).hexdigest()


def event_hash(session_id: uuid.UUID, *, description: str, name: str, start: str) -> str:
    """The hash of a trainer ride's event, its seven fields written by hand as `sent_hash` does."""
    return sha256(
        f'{{"category":"WORKOUT","description":"{description}",'
        f'"external_id":"{session_id}","indoor":true,"name":"{name}",'
        f'"start_date_local":"{start}","type":"Ride"}}'
    )


def run_check(engine: Engine, reader: Reader, now: datetime = NOW) -> Checked:
    return check(engine, reader, whose(engine), now=now)


# --- nothing changed -------------------------------------------------------------------------


def test_with_nothing_changed_one_read_is_made_and_nothing_stored_but_when(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    requests, writes = len(calendar.requests), len(calendar.writes)
    columns = five_columns(engine)

    done = run_check(engine, reader)

    assert done == Checked(looked=True, sessions=3, edited_outside=0, warning=0)
    (read,) = calendar.requests[requests:]
    assert (read.method, read.url.path) == ("GET", "/api/v1/athlete/0/events")
    assert dict(read.url.params) == {"oldest": "2027-01-13", "newest": "2027-01-26"}
    assert len(calendar.writes) == writes
    assert reader.clients == 1
    assert drift_rows(engine) == {}
    assert checked_at(engine) == NOW
    assert five_columns(engine) == columns


# --- changed, moved, deleted -----------------------------------------------------------------


def test_a_text_changed_there_is_stored_as_differing_with_its_hash(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%", color="#ff0000")
    columns = five_columns(engine)

    done = run_check(engine, reader)

    assert done == Checked(looked=True, sessions=3, edited_outside=1, warning=1)
    expected = event_hash(
        published.a,
        description="- 50m 56-75%",
        name="Made-up ride of the 14th",
        start="2027-01-14T18:00:00",
    )
    assert drift_rows(engine) == {published.a: ("differs", ["text"], expected, NOW, None, None)}
    assert five_columns(engine) == columns


def test_a_start_moved_inside_the_window_is_stored_as_differing(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_B, start_date_local="2027-01-20T07:00:00")

    run_check(engine, reader)

    ((session_id, (kind, fields, *_)),) = drift_rows(engine).items()
    assert (session_id, kind, fields) == (published.b, "differs", ["start"])


def test_an_event_moved_out_of_the_window_is_missing(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_C, start_date_local="2027-02-03T18:00:00")

    done = run_check(engine, reader)

    assert done == Checked(looked=True, sessions=3, edited_outside=1, warning=1)
    assert drift_rows(engine) == {published.c: ("missing", [], None, NOW, None, None)}


def test_an_event_deleted_there_is_missing(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.delete_as_the_athlete(EVENT_A)

    run_check(engine, reader)

    assert drift_rows(engine) == {published.a: ("missing", [], None, NOW, None, None)}


def test_an_event_changed_back_loses_its_row(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    run_check(engine, reader)
    assert set(drift_rows(engine)) == {published.a}
    calendar.edit_as_the_athlete(EVENT_A, name="Made-up ride of the 14th")

    done = run_check(engine, reader, LATER)

    assert done == Checked(looked=True, sessions=3, edited_outside=0, warning=0)
    assert drift_rows(engine) == {}
    assert checked_at(engine) == LATER


def test_the_same_calendar_read_twice_writes_nothing_but_when(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, indoor=False)
    calendar.delete_as_the_athlete(EVENT_B)
    run_check(engine, reader)
    rows = drift_rows(engine)
    # A row's xmin moves with every update of it, an equal value written included.
    with engine.connect() as connection:
        before = connection.execute(text("select xmin::text from planned_session_drift")).all()

    run_check(engine, reader, LATER)

    with engine.connect() as connection:
        after = connection.execute(text("select xmin::text from planned_session_drift")).all()
    assert sorted(after) == sorted(before)
    assert drift_rows(engine) == rows
    assert checked_at(engine) == LATER


# --- the athlete's answers -------------------------------------------------------------------


def test_an_acknowledgement_holds_over_the_same_edit_and_is_dropped_over_a_further_one(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    run_check(engine, reader)
    answer(engine, published.a, "acknowledged", NOW + timedelta(minutes=10))

    held = run_check(engine, reader, LATER)

    assert held == Checked(looked=True, sessions=3, edited_outside=1, warning=0)
    first_hash = event_hash(
        published.a,
        description="- 50m 56-75%",
        name="Made-up ride of the 14th",
        start="2027-01-14T18:00:00",
    )
    assert drift_rows(engine) == {
        published.a: (
            "differs",
            ["text"],
            first_hash,
            NOW,
            "acknowledged",
            NOW + timedelta(minutes=10),
        )
    }

    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    dropped = run_check(engine, reader, LATEST)

    assert dropped == Checked(looked=True, sessions=3, edited_outside=1, warning=1)
    second_hash = event_hash(
        published.a,
        description="- 50m 56-75%",
        name="Invented title",
        start="2027-01-14T18:00:00",
    )
    assert drift_rows(engine) == {
        published.a: ("differs", ["title", "text"], second_hash, LATEST, None, None)
    }


def test_an_acknowledgement_is_dropped_when_the_event_goes_missing(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    run_check(engine, reader)
    answer(engine, published.a, "acknowledged", LATER)
    calendar.delete_as_the_athlete(EVENT_A)

    run_check(engine, reader, LATEST)

    assert drift_rows(engine) == {published.a: ("missing", [], None, LATEST, None, None)}


def test_a_session_with_an_overwrite_asked_is_not_looked_at_and_its_row_stays(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    # Changed on purpose by piece 3 of step 21: an overwrite asked makes the
    # session one a publish updates, so the check leaves it alone, its row as it
    # was found, until the publish that sends it removes the row.
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    run_check(engine, reader)
    answer(engine, published.a, "overwrite", LATER)
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")

    done = run_check(engine, reader, LATEST)

    # The 19th's and the 21st's alone are looked at, both as sent.
    assert done == Checked(looked=True, sessions=2, edited_outside=0, warning=0)
    ((kind, fields, _, found_at, given, answered_at),) = drift_rows(engine).values()
    assert (kind, fields, found_at, given, answered_at) == (
        "differs",
        ["text"],
        NOW,
        "overwrite",
        LATER,
    )


# --- what is not looked at -------------------------------------------------------------------


def test_a_session_with_a_change_of_ours_waiting_is_not_looked_at_and_its_row_stays(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    run_check(engine, reader)
    rows = drift_rows(engine)
    # Changes of ours waiting on the 14th's and the 19th's sessions, both edited there
    # again; the 19th's has no row and gets none.
    with Session(engine) as session, session.begin():
        for one in (published.a, published.b):
            session.get_one(PlannedSessionRow, one).published_hash = STALE_HASH
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    calendar.edit_as_the_athlete(EVENT_B, name="Invented title")

    done = run_check(engine, reader, LATER)

    assert done == Checked(looked=True, sessions=1, edited_outside=0, warning=0)
    assert drift_rows(engine) == rows


def test_with_no_published_session_no_client_is_asked_and_nothing_written(
    engine: Engine, calendar: FakeCalendar, reader: Reader, sessions: Sessions
) -> None:
    done = run_check(engine, reader)

    assert done == Checked()
    assert calendar.requests == []
    assert reader.clients == 0
    assert checked_at(engine) is None


def test_with_no_athlete_nothing_is_done(
    engine: Engine, calendar: FakeCalendar, reader: Reader
) -> None:
    assert run_check(engine, reader) == Checked()
    assert calendar.requests == []


# --- failures and the lock -------------------------------------------------------------------


def test_a_read_that_fails_writes_nothing(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    run_check(engine, reader)
    rows = drift_rows(engine)
    calendar.delete_as_the_athlete(EVENT_B)
    calendar.fault_every("list_events", Fault.answer(500))

    with pytest.raises(IntervalsUnavailable):
        run_check(engine, reader, LATER)

    assert drift_rows(engine) == rows
    assert checked_at(engine) == NOW


def test_a_publish_holding_the_lock_refuses_the_check(
    engine: Engine,
    calendar: FakeCalendar,
    reader: Reader,
    published: Sessions,
    athlete_id: uuid.UUID,
) -> None:
    requests = len(calendar.requests)

    with one_at_a_time(engine, athlete_id), pytest.raises(PublishAlreadyRunning):
        run_check(engine, reader)

    assert len(calendar.requests) == requests
    assert reader.clients == 0
    assert checked_at(engine) is None


def test_the_check_takes_the_publishers_lock(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    # While the check reads the calendar, a publish is refused.
    refused: list[bool] = []
    handle = calendar.handle

    def handle_while_reading(request: Any) -> Any:
        try:
            publish(engine, writer(calendar), whose(engine), now=NOW)
        except PublishAlreadyRunning:
            refused.append(True)
        return handle(request)

    calendar.handle = handle_while_reading  # type: ignore[method-assign]
    run_check(engine, reader)

    assert refused == [True]


def test_the_check_sends_no_write_with_every_kind_of_edit(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    writes = len(calendar.writes)
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    calendar.edit_as_the_athlete(EVENT_B, start_date_local="2027-02-03T07:00:00")
    calendar.delete_as_the_athlete(EVENT_C)

    done = run_check(engine, reader)

    assert done == Checked(looked=True, sessions=3, edited_outside=3, warning=3)
    assert len(calendar.writes) == writes
    assert calendar.violations == []
    # Nothing on the athlete's calendar moved either.
    assert [event["id"] for event in calendar.events] == [EVENT_A, EVENT_B]
