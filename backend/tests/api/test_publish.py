"""The publisher: what a publish would do, and doing it against the stand-in calendar.

Nothing here reaches Intervals.icu: every client is the stand-in calendar's
(`tests.ingestion.fake_calendar`), which holds made-up events and fails a test
that sends a call the application keeps away from. Every athlete, plan,
session, event id and length is made up.

Today is Wednesday 13 January 2027, 12:00 in São Paulo (15:00 UTC): a publish
sends the sessions from the 13th to 13 + 13 = the 26th, both included. The
stand-in answers each event's length as the minutes of its `- <n>m` steps
times 60, and its load as one point a minute (`fake_calendar._write`).
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.db.models import Athlete
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from app.planner import store
from app.publishing.events import event_for, sent_hash
from tests.accounts import whose
from tests.api.made_up_plans import Made, ftp_step, lthr_step, store_plan
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion.fake import API_KEY
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar, Fault

pytestmark = pytest.mark.db

RUN = "/api/v1/publish/run"
STATUS = "/api/v1/publish/status"

SAO_PAULO = "America/Sao_Paulo"
NOW = datetime(2027, 1, 13, 15, 0, tzinfo=UTC)
TODAY = date(2027, 1, 13)
LAST_DAY = date(2027, 1, 26)

# The Mondays of the weeks of the 11th, the 18th and the 25th.
THIS_MONDAY = date(2027, 1, 11)
MONDAY = date(2027, 1, 18)
NEXT_MONDAY = date(2027, 1, 25)

MADE_AT = datetime(2027, 1, 10, 12, 0, tzinfo=UTC)
LATER = datetime(2027, 1, 13, 14, 0, tzinfo=UTC)

WRITES_OFF = "Publishing is turned off on this service"
ALREADY_RUNNING = "A publish is already running"
NO_KEY = "Intervals.icu is not connected: no API key is set for this account."
UNREACHABLE = "Intervals.icu could not be reached"
RATE_LIMITED = "Intervals.icu rate limit reached"
CANNOT_SEND = "Some sessions have targets of two kinds and cannot be sent."

# A made-up hash that no event of these tests has.
STALE_HASH = "0" * 64


def easy(day: date, start: time, minutes: int, title: str, environment: str = "trainer") -> Made:
    """A made-up easy ride of one step at 56-75% of an FTP of 250 W.

    0.56 x 250 = 140 W, 0.75 x 250 = 187.5, 188 W. Its text is `- <minutes>m 56-75%`.
    """
    return Made(
        day,
        start,
        title,
        float(minutes),
        ftp_step("work", minutes * 60, (0.56, 0.75), (140, 188)),
        environment=environment,
    )


def mixed(day: date) -> Made:
    """A made-up ride whose steps are against FTP and against LTHR: it has no text."""
    return Made(
        day,
        time(18, 0),
        "Made-up mixed ride",
        30.0,
        ftp_step("warmup", 600, (0.56, 0.75), (140, 188)),
        lthr_step("work", 1_200, (0.69, 0.83), (110, 133)),
    )


# --- the application ----------------------------------------------------------------------


class Clock:
    """A clock a test can move."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def calendar() -> Iterator[FakeCalendar]:
    """The stand-in calendar; at the end, it saw no call the application keeps away from."""
    made = FakeCalendar(timezone=SAO_PAULO)
    yield made
    assert made.violations == [], f"the calendar saw violations: {made.violations}"


class Connections:
    """The clients the application was handed, and how many database connections the
    application's engine had checked out at each request to the stand-in."""

    def __init__(self) -> None:
        self.clients = 0
        self.checked_out: list[int] = []


@pytest.fixture
def connections() -> Connections:
    return Connections()


@pytest.fixture
def make_api(
    migrated_database: str, calendar: FakeCalendar, clock: Clock, connections: Connections
) -> Iterator[Callable[..., TestClient]]:
    """The application on a real database, its every client the stand-in calendar's."""
    clients: list[TestClient] = []

    def make(
        *,
        writes: bool = True,
        key: bool = True,
        logged_in: bool = True,
        job_secret: str | None = None,
    ) -> TestClient:
        # A job secret only for the scheduled job's tests (test_publish_job.py).
        settings = make_settings(
            database_url=migrated_database,
            intervals_api_key=API_KEY if key else None,
            allow_intervals_writes=writes,
            job_secret=job_secret,
        )
        app = create_app(settings)
        engine: Engine = app.state.engine

        def handle(request: httpx2.Request) -> httpx2.Response:
            connections.checked_out.append(engine.pool.checkedout())  # type: ignore[attr-defined]
            return calendar.handle(request)

        def factory(key: SecretStr) -> IntervalsClient:
            connections.clients += 1
            return IntervalsClient(
                key.get_secret_value(),
                transport=httpx2.MockTransport(handle),
                sleep=calendar.sleep,
                allow_writes=settings.allow_intervals_writes,
            )

        if key:
            # Without a key the application's own factory stays: it refuses
            # before any client is built.
            app.state.intervals_client_factory = factory
        app.state.clock = clock
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        if logged_in:
            assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_api: Callable[..., TestClient]) -> TestClient:
    return make_api()


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone=SAO_PAULO)
        session.add(athlete)
        session.flush()
        return athlete.id


class Weeks:
    """The ids of the made-up sessions of three generated weeks."""

    def __init__(self, engine: Engine, athlete_id: uuid.UUID) -> None:
        # The week of the 11th: yesterday's ride, gone by and never sent; the
        # 14th's; and a ride of two target kinds on the 15th, which cannot be sent.
        self.yesterday, self.a, self.mixed = store_plan(
            engine,
            athlete_id,
            THIS_MONDAY,
            [
                easy(date(2027, 1, 12), time(18, 0), 40, "Made-up ride of the 12th"),
                easy(date(2027, 1, 14), time(18, 0), 45, "Made-up ride of the 14th"),
                mixed(date(2027, 1, 15)),
            ],
            made_at=MADE_AT,
        )
        # The week of the 18th: an outdoor ride on the 19th and a trainer ride on the 21st.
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
        # The week of the 25th: the 26th, the window's last day, and the 27th, after it.
        self.d, self.after = store_plan(
            engine,
            athlete_id,
            NEXT_MONDAY,
            [
                easy(date(2027, 1, 26), time(18, 0), 30, "Made-up ride of the 26th"),
                easy(date(2027, 1, 27), time(18, 0), 30, "Made-up ride of the 27th"),
            ],
            made_at=MADE_AT,
        )


@pytest.fixture
def weeks(engine: Engine, athlete_id: uuid.UUID) -> Weeks:
    return Weeks(engine, athlete_id)


# --- reading back -------------------------------------------------------------------------


def published(engine: Engine, session_id: uuid.UUID) -> tuple[Any, ...]:
    """The five columns of what was published of a session."""
    with Session(engine) as session:
        row = session.get_one(PlannedSessionRow, session_id)
        return (
            row.remote_event_id,
            row.published_hash,
            row.published_at,
            row.remote_seconds,
            row.remote_load,
        )


NOT_PUBLISHED = (None, None, None, None, None)


def hash_of(engine: Engine, session_id: uuid.UUID) -> str:
    """The hash of the event that publishes the stored session, by piece 1's functions."""
    with Session(engine) as session:
        row = session.get_one(PlannedSessionRow, session_id)
        (value,) = store.session_values([row])
        event = event_for(row.id, row.title, value)
        assert event is not None
        return sent_hash(event)


def counts(
    created: int = 0,
    updated: int = 0,
    removed: int = 0,
    unchanged: int = 0,
    cannot: int = 0,
    *,
    looked: bool = False,
    look_failed: bool = False,
) -> dict[str, int | bool]:
    return {
        "created": created,
        "updated": updated,
        "removed": removed,
        "unchanged": unchanged,
        "cannot": cannot,
        "looked": looked,
        "look_failed": look_failed,
        # No race is inside the window of these sessions' tests (step B2 of stage 5,
        # part 2; the legs' own tests are `test_publish_race_legs.py`).
        "race_legs_created": 0,
        "race_legs_updated": 0,
        "race_legs_removed": 0,
        "race_legs_unchanged": 0,
        "race_legs_cannot": 0,
    }


# The one read of the check for outside edits after a publish (step 21 of stage 3):
# the events of the window, today to today + 13.
CHECK_READ = ("GET", "/api/v1/athlete/0/events")


def reads_since(calendar: FakeCalendar, requests: int) -> list[tuple[str, str]]:
    """The method and path of every request the calendar was sent since the first `requests`."""
    return [(one.method, one.url.path) for one in calendar.requests[requests:]]


def run(api: TestClient) -> dict[str, Any]:
    response = api.post(RUN)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def external_ids(calendar: FakeCalendar) -> list[str | None]:
    return [event["external_id"] for event in calendar.events]


# --- the run ------------------------------------------------------------------------------


def test_a_run_creates_what_is_in_the_window_and_stores_what_the_answer_says(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    answer = run(api)

    # The 14th, the 19th, the 21st and the 26th; the mixed ride of the 15th cannot.
    # Then the calendar is read for the check for outside edits.
    assert answer == counts(created=4, cannot=1, looked=True)
    # Sent in one upsert matched on external_id, by day: ids 5001 to 5004.
    (write,) = calendar.writes
    assert (write.method, write.url.path) == ("POST", "/api/v1/athlete/0/events/bulk")
    assert dict(write.url.params) == {
        "upsert": "true",
        "upsertOnUid": "false",
        "updatePlanApplied": "false",
    }
    assert external_ids(calendar) == [str(weeks.a), str(weeks.b), str(weeks.c), str(weeks.d)]
    first = FIRST_EVENT_ID
    # 45 minutes is 45 x 60 = 2,700 s and 45 points; 30 minutes is 1,800 s and 30.
    assert published(engine, weeks.a) == (first, hash_of(engine, weeks.a), NOW, 2_700, 45)
    assert published(engine, weeks.b) == (first + 1, hash_of(engine, weeks.b), NOW, 1_800, 30)
    assert published(engine, weeks.c) == (first + 2, hash_of(engine, weeks.c), NOW, 2_700, 45)
    assert published(engine, weeks.d) == (first + 3, hash_of(engine, weeks.d), NOW, 1_800, 30)
    # Gone by, after the window, or of two kinds: nothing sent, nothing stored.
    for one in (weeks.yesterday, weeks.after, weeks.mixed):
        assert published(engine, one) == NOT_PUBLISHED
    # What each event says is piece 1's: here, that the right one went to each session.
    by_id = {event["external_id"]: event for event in calendar.events}
    assert by_id[str(weeks.b)]["indoor"] is False
    assert by_id[str(weeks.a)]["indoor"] is True
    assert by_id[str(weeks.a)]["start_date_local"] == "2027-01-14T18:00:00"
    assert by_id[str(weeks.a)]["description"] == "- 45m 56-75%"


def test_a_second_run_sends_nothing_and_answers_them_as_unchanged(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    run(api)
    requests = len(calendar.requests)
    stored = [published(engine, one) for one in (weeks.a, weeks.b, weeks.c, weeks.d)]
    clock.now = NOW + timedelta(minutes=5)

    answer = run(api)

    assert answer == counts(unchanged=4, cannot=1, looked=True)
    # Nothing sent: the check's one read alone.
    assert reads_since(calendar, requests) == [CHECK_READ]
    assert [published(engine, one) for one in (weeks.a, weeks.b, weeks.c, weeks.d)] == stored


def test_a_published_session_whose_hash_differs_is_sent_again_under_its_external_id(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    run(api)
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, weeks.a).published_hash = STALE_HASH
    later = NOW + timedelta(hours=1)
    clock.now = later

    answer = run(api)

    assert answer == counts(updated=1, unchanged=3, cannot=1, looked=True)
    (update,) = calendar.writes[1:]
    assert update.url.path == "/api/v1/athlete/0/events/bulk"
    # One event for it still, the same one, and the hash of what was sent stored.
    (event,) = calendar.with_external_id(str(weeks.a))
    assert event["id"] == FIRST_EVENT_ID
    assert published(engine, weeks.a) == (
        FIRST_EVENT_ID,
        hash_of(engine, weeks.a),
        later,
        2_700,
        45,
    )
    assert len(calendar.events) == 4


def test_a_replaced_weeks_events_are_deleted_by_id_and_the_new_plans_created(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID, weeks: Weeks
) -> None:
    run(api)
    # The week of the 18th generated again: one ride, on the 20th.
    (new,) = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 20), time(18, 0), 50, "Made-up ride of the 20th")],
        made_at=LATER,
    )

    answer = run(api)

    assert answer == counts(created=1, removed=2, unchanged=2, cannot=1, looked=True)
    delete, upsert = calendar.writes[1:]
    assert (delete.method, delete.url.path) == ("PUT", "/api/v1/athlete/0/events/bulk-delete")
    # By the events' own ids, 5002 and 5003, never by external_id.
    assert delete.content == b'[{"id":5002},{"id":5003}]'
    assert upsert.url.path == "/api/v1/athlete/0/events/bulk"
    assert published(engine, weeks.b) == published(engine, weeks.c) == NOT_PUBLISHED
    # 50 minutes is 3,000 s and 50 points; the next id is 5005.
    assert published(engine, new) == (FIRST_EVENT_ID + 4, hash_of(engine, new), NOW, 3_000, 50)
    assert external_ids(calendar) == [str(weeks.a), str(weeks.d), str(new)]


def test_a_replaced_week_on_days_gone_by_has_its_events_removed_too(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    clock: Clock,
    athlete_id: uuid.UUID,
    weeks: Weeks,
) -> None:
    run(api)
    # The week of the 11th generated again, with no session at all, and seen
    # on Saturday the 16th, when the 14th is gone by.
    store_plan(engine, athlete_id, THIS_MONDAY, [], made_at=LATER)
    clock.now = datetime(2027, 1, 16, 15, 0, tzinfo=UTC)

    answer = run(api)

    # The window is now the 16th to 16 + 13 = the 29th: the 27th's ride comes
    # into it and is created, and the mixed ride of the 15th is gone by.
    assert answer == counts(created=1, removed=1, unchanged=3, looked=True)
    delete, upsert = calendar.writes[1:]
    assert delete.content == b'[{"id":5001}]'
    assert upsert.url.path == "/api/v1/athlete/0/events/bulk"
    assert published(engine, weeks.a) == NOT_PUBLISHED
    assert external_ids(calendar) == [str(weeks.b), str(weeks.c), str(weeks.d), str(weeks.after)]


def test_an_event_deleted_on_the_far_side_is_cleared_all_the_same(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID, weeks: Weeks
) -> None:
    run(api)
    # The athlete deleted the 19th's event in Intervals.icu.
    with calendar.connect(allow_writes=True) as elsewhere:
        assert elsewhere.delete_events_by_id([FIRST_EVENT_ID + 1]) == 1
    store_plan(engine, athlete_id, MONDAY, [], made_at=LATER)

    answer = run(api)

    # Asked to delete 5002 and 5003, the calendar deleted one: both are cleared.
    assert answer == counts(removed=2, unchanged=2, cannot=1, looked=True)
    assert calendar.writes[-1].content == b'[{"id":5002},{"id":5003}]'
    assert published(engine, weeks.b) == published(engine, weeks.c) == NOT_PUBLISHED
    assert external_ids(calendar) == [str(weeks.a), str(weeks.d)]


def test_during_each_call_the_run_holds_one_connection_the_locks(
    api: TestClient, connections: Connections, athlete_id: uuid.UUID, engine: Engine, weeks: Weeks
) -> None:
    run(api)
    store_plan(engine, athlete_id, MONDAY, [], made_at=LATER)
    run(api)

    # The upsert of the first run and its check's read, then the delete of the second
    # and its check's read.
    assert connections.checked_out == [1, 1, 1, 1]


# --- an edited week (step 11 of stage 3) -------------------------------------------------

# The columns of a stored session that a session added by hand does not copy: its
# own id and time stored, and the five of what was published.
_NOT_COPIED = {
    "id",
    "created_at",
    "remote_event_id",
    "published_hash",
    "published_at",
    "remote_seconds",
    "remote_load",
}


def edit_by_hand(engine: Engine, weeks: Weeks) -> uuid.UUID:
    """After a publish, edit the stored rows as the commands would: the 14th's ride
    skipped, the 19th's deleted, the 21st's moved from 18:00 to 06:30, and a ride
    added on the 25th to the week of the 25th, a copy of the 26th's. Answers the
    added session's id."""
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, weeks.a).status = "skipped"
        session.get_one(PlannedSessionRow, weeks.b).status = "deleted"
        moved = session.get_one(PlannedSessionRow, weeks.c)
        moved.start_time = time(6, 30)
        moved.origin, moved.locked = "manual", True
        like = session.get_one(PlannedSessionRow, weeks.d)
        added = PlannedSessionRow(
            **{
                column.key: getattr(like, column.key)
                for column in PlannedSessionRow.__table__.columns
                if column.key not in _NOT_COPIED
            }
        )
        added.local_date = date(2027, 1, 25)
        added.title = "Made-up ride added on the 25th"
        added.origin, added.locked = "manual", True
        session.add(added)
        session.flush()
        return added.id


def test_after_an_edit_the_status_counts_the_update_the_create_and_the_removals(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    run(api)
    requests = len(calendar.requests)
    edit_by_hand(engine, weeks)

    answer = status_of(api)

    assert {
        key: answer[key] for key in ("to_create", "to_update", "to_remove", "unchanged", "cannot")
    } == {
        # The ride added on the 25th.
        "to_create": 1,
        # The 21st's, moved.
        "to_update": 1,
        # The 14th's, skipped, and the 19th's, deleted.
        "to_remove": 2,
        # The 26th's.
        "unchanged": 1,
        # The mixed ride of the 15th, as before.
        "cannot": 1,
    }
    assert answer["pending"] is True
    # The edit and the status sent nothing.
    assert len(calendar.requests) == requests


def test_an_edited_week_is_carried_out_by_the_next_publish_and_a_third_sends_nothing(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    run(api)
    added = edit_by_hand(engine, weeks)
    later = NOW + timedelta(hours=1)
    clock.now = later

    answer = run(api)

    assert answer == counts(created=1, updated=1, removed=2, unchanged=1, cannot=1, looked=True)
    delete, upsert = calendar.writes[1:]
    # The skipped 14th's and the deleted 19th's events, by their own ids 5001 and 5002.
    assert (delete.method, delete.url.path) == ("PUT", "/api/v1/athlete/0/events/bulk-delete")
    assert delete.content == b'[{"id":5001},{"id":5002}]'
    assert (upsert.method, upsert.url.path) == ("POST", "/api/v1/athlete/0/events/bulk")
    assert dict(upsert.url.params) == {
        "upsert": "true",
        "upsertOnUid": "false",
        "updatePlanApplied": "false",
    }
    assert calendar.with_external_id(str(weeks.a)) == []
    assert calendar.with_external_id(str(weeks.b)) == []
    assert published(engine, weeks.a) == published(engine, weeks.b) == NOT_PUBLISHED
    # The moved ride: the same event, 5003, at its new start, and the new hash stored.
    (moved,) = calendar.with_external_id(str(weeks.c))
    assert moved["id"] == FIRST_EVENT_ID + 2
    assert moved["start_date_local"] == "2027-01-21T06:30:00"
    assert published(engine, weeks.c) == (
        FIRST_EVENT_ID + 2,
        hash_of(engine, weeks.c),
        later,
        2_700,
        45,
    )
    # The added ride: a new event, the next id 5005; 30 minutes is 1,800 s and 30 points.
    (new,) = calendar.with_external_id(str(added))
    assert new["id"] == FIRST_EVENT_ID + 4
    assert new["start_date_local"] == "2027-01-25T18:00:00"
    assert published(engine, added) == (
        FIRST_EVENT_ID + 4,
        hash_of(engine, added),
        later,
        1_800,
        30,
    )
    assert external_ids(calendar) == [str(weeks.c), str(weeks.d), str(added)]

    requests = len(calendar.requests)
    clock.now = later + timedelta(minutes=5)

    again = run(api)

    assert again == counts(unchanged=3, cannot=1, looked=True)
    assert reads_since(calendar, requests) == [CHECK_READ]


# --- failures -----------------------------------------------------------------------------


@pytest.fixture
def replaced(api: TestClient, engine: Engine, athlete_id: uuid.UUID, weeks: Weeks) -> uuid.UUID:
    """After a first run, the week of the 18th generated again with one ride on the 20th."""
    run(api)
    (new,) = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 20), time(18, 0), 50, "Made-up ride of the 20th")],
        made_at=LATER,
    )
    return new


def test_a_delete_that_fails_stores_nothing_and_sends_nothing_more(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks, replaced: uuid.UUID
) -> None:
    calendar.fault_every("bulk_delete", Fault.answer(500))
    writes = len(calendar.writes)

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (502, {"detail": UNREACHABLE})
    assert [one.url.path for one in calendar.writes[writes:]] == [
        "/api/v1/athlete/0/events/bulk-delete"
    ]
    assert published(engine, weeks.b)[0] == FIRST_EVENT_ID + 1
    assert published(engine, weeks.c)[0] == FIRST_EVENT_ID + 2
    assert published(engine, replaced) == NOT_PUBLISHED


def test_when_the_delete_works_and_the_upsert_fails_the_removal_stays_stored(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks, replaced: uuid.UUID
) -> None:
    calendar.fault_every("upsert_events", Fault.answer(500))

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (502, {"detail": UNREACHABLE})
    assert published(engine, weeks.b) == published(engine, weeks.c) == NOT_PUBLISHED
    assert published(engine, replaced) == NOT_PUBLISHED
    assert external_ids(calendar) == [str(weeks.a), str(weeks.d)]


def test_an_upsert_whose_outcome_is_unknown_stores_nothing_and_the_next_run_makes_no_copy(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    # The upsert lands, and its answer is lost.
    calendar.fault_every("upsert_events", Fault.cut(httpx2.ReadTimeout("made up: cut")))

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (502, {"detail": UNREACHABLE})
    for one in (weeks.a, weeks.b, weeks.c, weeks.d):
        assert published(engine, one) == NOT_PUBLISHED
    assert len(calendar.events) == 4

    calendar.stop_faults()
    answer = run(api)

    # Sent again, the four match on external_id: still one event each.
    assert answer == counts(created=4, cannot=1, looked=True)
    assert external_ids(calendar) == [str(weeks.a), str(weeks.b), str(weeks.c), str(weeks.d)]
    assert [published(engine, one)[0] for one in (weeks.a, weeks.b, weeks.c, weeks.d)] == [
        FIRST_EVENT_ID,
        FIRST_EVENT_ID + 1,
        FIRST_EVENT_ID + 2,
        FIRST_EVENT_ID + 3,
    ]


def test_a_rate_limit_answers_503_with_the_wait(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    calendar.fault_every("upsert_events", Fault.answer(429, headers={"Retry-After": "120"}))

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (503, {"detail": RATE_LIMITED})
    assert response.headers["retry-after"] == "120"
    assert published(engine, weeks.a) == NOT_PUBLISHED


def test_an_answer_that_lacks_an_event_sent_stores_the_others_then_fails(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    # Applied, and answered with the 14th's event alone, plus one that was not
    # sent and one with no external_id, which are passed over.
    calendar.fault_every(
        "upsert_events",
        Fault.garbled(
            [
                {
                    "id": FIRST_EVENT_ID,
                    "external_id": str(weeks.a),
                    "moving_time": 2_700,
                    "icu_training_load": 45,
                },
                {"id": 9001, "external_id": str(weeks.after)},
                {"id": 9002},
            ]
        ),
    )

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (502, {"detail": UNREACHABLE})
    assert published(engine, weeks.a) == (FIRST_EVENT_ID, hash_of(engine, weeks.a), NOW, 2_700, 45)
    for one in (weeks.b, weeks.c, weeks.d, weeks.after):
        assert published(engine, one) == NOT_PUBLISHED


def test_an_answer_with_no_length_and_no_load_stores_none_of_them(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID
) -> None:
    (one,) = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 19), time(7, 0), 30, "Made-up ride of the 19th")],
        made_at=MADE_AT,
    )
    calendar.fault_every(
        "upsert_events", Fault.garbled([{"id": FIRST_EVENT_ID, "external_id": str(one)}])
    )

    assert run(api) == counts(created=1, looked=True)
    assert published(engine, one) == (FIRST_EVENT_ID, hash_of(engine, one), NOW, None, None)


# --- refusals -----------------------------------------------------------------------------


def test_with_writes_off_the_run_is_refused_and_nothing_is_asked(
    make_api: Callable[..., TestClient],
    engine: Engine,
    calendar: FakeCalendar,
    connections: Connections,
    weeks: Weeks,
) -> None:
    api = make_api(writes=False)

    response = api.post(RUN)
    status = api.get(STATUS)

    assert (response.status_code, response.json()) == (409, {"detail": WRITES_OFF})
    assert calendar.requests == []
    assert connections.clients == 0
    assert published(engine, weeks.a) == NOT_PUBLISHED
    assert status.status_code == 200
    assert status.json()["writes_allowed"] is False
    assert status.json()["to_create"] == 4


def test_with_no_api_key_the_run_says_so(
    make_api: Callable[..., TestClient], engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    api = make_api(key=False)

    response = api.post(RUN)

    assert (response.status_code, response.json()) == (409, {"detail": NO_KEY})
    assert calendar.requests == []
    assert published(engine, weeks.a) == NOT_PUBLISHED


def test_a_run_while_another_holds_the_lock_is_refused(
    api: TestClient, migrated_database: str, calendar: FakeCalendar, weeks: Weeks
) -> None:
    other_engine = create_engine(migrated_database)
    with other_engine.connect() as other:
        wait_for_lock(other, "intervals-publish", whose(other_engine))

        response = api.post(RUN)

    other_engine.dispose()
    assert (response.status_code, response.json()) == (409, {"detail": ALREADY_RUNNING})
    assert calendar.requests == []


def test_before_there_is_an_athlete_a_run_does_nothing(
    api: TestClient, calendar: FakeCalendar, connections: Connections
) -> None:
    assert run(api) == counts()
    assert calendar.requests == []
    assert connections.clients == 0


def test_with_nothing_to_send_no_client_is_built(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    connections: Connections,
    athlete_id: uuid.UUID,
) -> None:
    # The 27th is after the window's last day, the 26th.
    store_plan(
        engine,
        athlete_id,
        NEXT_MONDAY,
        [easy(date(2027, 1, 27), time(18, 0), 30, "Made-up ride of the 27th")],
        made_at=MADE_AT,
    )

    assert run(api) == counts()
    assert connections.clients == 0
    assert calendar.requests == []


def test_the_routes_need_a_login(
    make_api: Callable[..., TestClient], calendar: FakeCalendar
) -> None:
    anonymous = make_api(logged_in=False)

    assert anonymous.post(RUN).status_code == 401
    assert anonymous.get(STATUS).status_code == 401
    assert calendar.requests == []


# --- the status ---------------------------------------------------------------------------


def status_of(api: TestClient) -> dict[str, Any]:
    response = api.get(STATUS)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    answer: dict[str, Any] = response.json()
    return answer


def test_before_there_is_an_athlete_the_status_has_no_window_and_nothing_to_do(
    api: TestClient, calendar: FakeCalendar
) -> None:
    assert status_of(api) == {
        "writes_allowed": True,
        "today": None,
        "first_day": None,
        "last_day": None,
        "to_create": 0,
        "to_update": 0,
        "to_remove": 0,
        "unchanged": 0,
        "cannot": 0,
        "pending": False,
        "cannot_sentence": None,
        "last_published_at": None,
        "checked_at": None,
        "outside": [],
        "edited_outside": 0,
        "warning": 0,
        "race_legs": [],
    }
    assert calendar.requests == []


def test_the_status_counts_what_a_run_would_do_and_asks_nothing(
    api: TestClient, calendar: FakeCalendar, connections: Connections, weeks: Weeks
) -> None:
    assert status_of(api) == {
        "writes_allowed": True,
        "today": "2027-01-13",
        "first_day": "2027-01-13",
        "last_day": "2027-01-26",
        "to_create": 4,
        "to_update": 0,
        "to_remove": 0,
        "unchanged": 0,
        "cannot": 1,
        "pending": True,
        "cannot_sentence": CANNOT_SEND,
        "last_published_at": None,
        "checked_at": None,
        "outside": [],
        "edited_outside": 0,
        "warning": 0,
        "race_legs": [],
    }
    assert calendar.requests == []
    assert connections.clients == 0


def test_after_a_run_and_a_replaced_week_the_status_says_what_is_left(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    clock: Clock,
    athlete_id: uuid.UUID,
    weeks: Weeks,
) -> None:
    run(api)
    requests = len(calendar.requests)
    clock.now = NOW + timedelta(hours=1)
    assert status_of(api) | {"last_published_at": None, "checked_at": None} == {
        "writes_allowed": True,
        "today": "2027-01-13",
        "first_day": "2027-01-13",
        "last_day": "2027-01-26",
        "to_create": 0,
        "to_update": 0,
        "to_remove": 0,
        "unchanged": 4,
        "cannot": 1,
        "pending": False,
        "cannot_sentence": CANNOT_SEND,
        "last_published_at": None,
        "checked_at": None,
        "outside": [],
        "edited_outside": 0,
        "warning": 0,
        "race_legs": [],
    }
    # 15:00 UTC, as an instant with its zone; the check after the publish read then too.
    assert datetime.fromisoformat(status_of(api)["last_published_at"]) == NOW
    assert datetime.fromisoformat(status_of(api)["checked_at"]) == NOW

    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 20), time(18, 0), 50, "Made-up ride of the 20th")],
        made_at=LATER,
    )
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, weeks.a).published_hash = STALE_HASH

    answer = status_of(api)

    assert {key: answer[key] for key in ("to_create", "to_update", "to_remove", "unchanged")} == {
        "to_create": 1,
        "to_update": 1,
        "to_remove": 2,
        # The 26th's alone: the 14th's is to update, the 19th's and 21st's to remove.
        "unchanged": 1,
    }
    assert answer["pending"] is True
    assert len(calendar.requests) == requests


def test_the_status_with_nothing_that_cannot_be_sent_has_no_sentence(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID
) -> None:
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [easy(date(2027, 1, 19), time(7, 0), 30, "Made-up ride of the 19th")],
        made_at=MADE_AT,
    )

    answer = status_of(api)

    assert (answer["to_create"], answer["cannot"], answer["cannot_sentence"]) == (1, 0, None)
