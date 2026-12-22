"""The publisher reads the athlete's overwrite (spec 14.4; step 21 of stage 3).

Against the stand-in calendar, through the real `publish()`, as the check's own
tests do (`test_check.py`, whose fixtures these are): three made-up rides are
published, events 5001 (the 14th), 5002 (the 19th) and 5003 (the 21st), the
stand-in's events are changed or deleted as the athlete would, the check marks
them, and the athlete's answer is written as `app.publishing.answers` writes it.
Every athlete, plan, session, event id and text is made up.

Today is Wednesday 13 January 2027, 12:00 in São Paulo (15:00 UTC).
"""

import uuid
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import PlannedSession as PlannedSessionRow
from app.publishing.check import check
from app.publishing.publish import Published, publish
from tests.accounts import whose
from tests.api.test_publish import NOW, hash_of
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar
from tests.publishing import test_check as checking
from tests.publishing.test_check import (
    EVENT_A,
    EVENT_B,
    Reader,
    Sessions,
    answer,
    drift_rows,
    writer,
)

pytestmark = pytest.mark.db

# The fixtures of the check's own tests. Pytest finds a fixture by the name it has
# in this module.
calendar = checking.calendar
reader = checking.reader
athlete_id = checking.athlete_id
sessions = checking.sessions
published = checking.published

LATER = NOW + timedelta(hours=2)
LATEST = NOW + timedelta(hours=5)

# The 14th's event as the publish sent it: a trainer ride of 45 minutes at 56-75%.
OURS_A = {
    "category": "WORKOUT",
    "start_date_local": "2027-01-14T18:00:00",
    "type": "Ride",
    "name": "Made-up ride of the 14th",
    "description": "- 45m 56-75%",
    "indoor": True,
}


def sent_fields(event: dict[str, object]) -> dict[str, object]:
    return {name: event[name] for name in OURS_A}


def five(engine: Engine, session_id: uuid.UUID) -> tuple[object, ...]:
    with Session(engine) as session:
        row = session.get_one(PlannedSessionRow, session_id)
        return (
            row.remote_event_id,
            row.published_hash,
            row.published_at,
            row.remote_seconds,
            row.remote_load,
        )


def test_an_event_changed_there_and_overwritten_is_ours_again_and_its_row_gone(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%", name="Invented title")
    check(engine, reader, whose(engine), now=NOW)
    answer(engine, published.a, "overwrite", NOW + timedelta(minutes=10))
    writes = len(calendar.writes)

    done = publish(engine, writer(calendar), whose(engine), now=LATER)

    assert done == Published(updated=1, unchanged=2)
    # One upsert matched on external_id, and nothing else.
    (upsert,) = calendar.writes[writes:]
    assert (upsert.method, upsert.url.path) == ("POST", "/api/v1/athlete/0/events/bulk")
    (event,) = calendar.with_external_id(str(published.a))
    assert event["id"] == EVENT_A
    assert sent_fields(event) == OURS_A
    # The same id and hash, sent again now; 45 minutes is 2,700 s and 45 points.
    assert five(engine, published.a) == (EVENT_A, hash_of(engine, published.a), LATER, 2_700, 45)
    assert drift_rows(engine) == {}

    again = publish(engine, writer(calendar), whose(engine), now=LATEST)

    assert again == Published(unchanged=3)
    assert len(calendar.writes) == writes + 1


def test_an_event_deleted_there_and_overwritten_stands_again_under_a_new_id(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.delete_as_the_athlete(EVENT_A)
    check(engine, reader, whose(engine), now=NOW)
    answer(engine, published.a, "overwrite", NOW + timedelta(minutes=10))

    done = publish(engine, writer(calendar), whose(engine), now=LATER)

    assert done == Published(updated=1, unchanged=2)
    # The stand-in made 5001 to 5003 for the first publish: the upsert creates 5004.
    (event,) = calendar.with_external_id(str(published.a))
    assert event["id"] == FIRST_EVENT_ID + 3
    assert sent_fields(event) == OURS_A
    assert five(engine, published.a) == (
        FIRST_EVENT_ID + 3,
        hash_of(engine, published.a),
        LATER,
        2_700,
        45,
    )
    assert drift_rows(engine) == {}
    # Looked at again, it is as sent.
    assert check(engine, reader, whose(engine), now=LATEST).edited_outside == 0


def test_an_acknowledged_session_is_not_sent_and_keeps_its_row(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    check(engine, reader, whose(engine), now=NOW)
    answer(engine, published.a, "acknowledged", NOW + timedelta(minutes=10))
    rows = drift_rows(engine)
    writes = len(calendar.writes)

    done = publish(engine, writer(calendar), whose(engine), now=LATER)

    assert done == Published(unchanged=3)
    assert len(calendar.writes) == writes
    assert drift_rows(engine) == rows
    (event,) = calendar.with_external_id(str(published.a))
    assert event["description"] == "- 50m 56-75%"


def test_a_session_skipped_loses_its_row_with_its_event(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    calendar.edit_as_the_athlete(EVENT_B, name="Invented title")
    check(engine, reader, whose(engine), now=NOW)
    assert set(drift_rows(engine)) == {published.b}
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, published.b).status = "skipped"

    done = publish(engine, writer(calendar), whose(engine), now=LATER)

    assert done == Published(removed=1, unchanged=2)
    assert calendar.writes[-1].content == b'[{"id":5002}]'
    assert five(engine, published.b) == (None, None, None, None, None)
    assert drift_rows(engine) == {}


def test_a_session_changed_by_us_and_sent_loses_its_row(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    # A change of ours waiting is sent by the next publish anyway (a ruling approved
    # with the plan); the publish that sends it removes the row.
    calendar.edit_as_the_athlete(EVENT_A, indoor=False)
    check(engine, reader, whose(engine), now=NOW)
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, published.a).start_time = time(6, 30)

    done = publish(engine, writer(calendar), whose(engine), now=LATER)

    assert done == Published(updated=1, unchanged=2)
    (event,) = calendar.with_external_id(str(published.a))
    assert (event["start_date_local"], event["indoor"]) == ("2027-01-14T06:30:00", True)
    assert drift_rows(engine) == {}


def test_the_day_of_the_window_is_the_athletes(
    engine: Engine, calendar: FakeCalendar, reader: Reader, published: Sessions
) -> None:
    # On Friday the 15th the 14th's session is gone by: no publish sends it, so an
    # overwrite stored for it changes nothing and its row stays.
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    check(engine, reader, whose(engine), now=NOW)
    answer(engine, published.a, "overwrite", NOW + timedelta(minutes=10))
    friday = datetime(2027, 1, 15, 15, 0, tzinfo=NOW.tzinfo)
    writes = len(calendar.writes)

    done = publish(engine, writer(calendar), whose(engine), now=friday)

    # The window is now the 15th to 15 + 13 = the 28th: the 27th's ride comes into
    # it and is created, alone in the upsert; the 19th's and the 21st's are as sent.
    assert done == Published(created=1, unchanged=2)
    (upsert,) = calendar.writes[writes:]
    assert b"Made-up ride of the 27th" in upsert.content
    assert b"Made-up ride of the 14th" not in upsert.content
    (event,) = calendar.with_external_id(str(published.a))
    assert event["name"] == "Invented title"
    assert set(drift_rows(engine)) == {published.a}
