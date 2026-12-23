"""The check for outside edits and the athlete's answers, through the routes (spec 14.4, 16).

Step 21 of stage 3. Nothing here reaches Intervals.icu: every client is the
stand-in calendar's, through the fixtures of `test_publish.py`, and the events
are changed there as the athlete would change them in Intervals.icu. Every
athlete, plan, session, event id and text is made up.

Today is Wednesday 13 January 2027, as in `test_publish.py`: a publish sends
the sessions from the 13th to the 26th, both included. A first publish
creates 5001 (the 14th), 5002 (the 19th), 5003 (the 21st) and 5004 (the 26th);
the mixed ride of the 15th cannot be sent.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.db.models import PlannedSession as PlannedSessionRow
from app.db.models import PlannedSessionDrift
from tests.accounts import whose
from tests.api import test_publish as publishing
from tests.api.made_up_plans import store_plan
from tests.api.test_jobs import JOB_SECRET, WITH_THE_SECRET
from tests.api.test_publish import (
    ALREADY_RUNNING,
    CHECK_READ,
    NO_KEY,
    NOW,
    STATUS,
    THIS_MONDAY,
    Clock,
    Weeks,
    counts,
    easy,
    reads_since,
    run,
    status_of,
)
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar, Fault

pytestmark = pytest.mark.db

# The fixtures of Publish's own tests. Pytest finds a fixture by the name it has in
# this module.
calendar = publishing.calendar
clock = publishing.clock
connections = publishing.connections
make_api = publishing.make_api
api = publishing.api
athlete_id = publishing.athlete_id
weeks = publishing.weeks

CHECK = "/api/v1/publish/check"
OUTSIDE = "/api/v1/publish/outside"
SESSIONS = "/api/v1/plan/sessions"
JOB = "/api/internal/jobs/publish"

EVENT_A = FIRST_EVENT_ID
EVENT_B = FIRST_EVENT_ID + 1

LATER = NOW + timedelta(hours=1)
LATEST = NOW + timedelta(hours=2)
# Friday the 15th, 12:00 in São Paulo: the 14th is gone by.
FRIDAY = datetime(2027, 1, 15, 15, 0, tzinfo=UTC)

# The sentences, written out here rather than taken from the modules.
NO_SUCH_SESSION = "There is no such planned session"
NOT_EDITED_OUTSIDE = "That session is not marked as edited outside"
NOT_SENT_FROM_HERE = "A publish no longer sends that session, so it takes no answer"
UNREACHABLE = "Intervals.icu could not be reached"


def answer(api: TestClient, session_id: uuid.UUID, given: str) -> httpx2.Response:
    return api.post(f"{OUTSIDE}/{session_id}", json={"answer": given})


def checked(api: TestClient) -> dict[str, Any]:
    response = api.post(CHECK)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    found: dict[str, Any] = response.json()
    return found


def outside_entry(
    session_id: uuid.UUID,
    day: str,
    start: str,
    title: str,
    kind: str,
    fields: list[str],
    given: str | None,
) -> dict[str, Any]:
    return {
        "id": str(session_id),
        "day": day,
        "start": start,
        "title": title,
        "sport": "bike",
        "kind": kind,
        "fields": fields,
        "answer": given,
    }


def a_differs(given: str | None) -> dict[str, Any]:
    return {
        "kind": "differs",
        "fields": ["text"],
        "answer": given,
        "takes_answer": True,
    }


@pytest.fixture
def edited(api: TestClient, calendar: FakeCalendar, clock: Clock, weeks: Weeks) -> Weeks:
    """After a first publish, the 14th's text changed in Intervals.icu and the 19th's event
    deleted there, then the check run an hour later."""
    assert run(api) == counts(created=4, cannot=1, looked=True)
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")
    calendar.delete_as_the_athlete(EVENT_B)
    clock.now = LATER
    assert checked(api) == {"looked": True, "sessions": 4, "edited_outside": 2, "warning": 2}
    return weeks


def drift_answer(engine: Engine, session_id: uuid.UUID) -> tuple[str | None, datetime | None]:
    with Session(engine) as session:
        row = session.get_one(PlannedSessionDrift, session_id)
        return row.answer, row.answered_at


# --- the check -------------------------------------------------------------------------------


def test_before_any_check_the_status_has_no_time_and_nothing_outside(
    api: TestClient, calendar: FakeCalendar, weeks: Weeks
) -> None:
    answer_ = status_of(api)

    assert (answer_["checked_at"], answer_["outside"]) == (None, [])
    assert (answer_["edited_outside"], answer_["warning"]) == (0, 0)
    assert calendar.requests == []


def test_a_check_marks_an_event_changed_and_one_deleted_and_the_status_lists_them(
    api: TestClient, calendar: FakeCalendar, edited: Weeks
) -> None:
    requests = len(calendar.requests)

    found = status_of(api)

    assert found["outside"] == [
        outside_entry(
            edited.a, "2027-01-14", "18:00", "Made-up ride of the 14th", "differs", ["text"], None
        ),
        outside_entry(
            edited.b, "2027-01-19", "07:00", "Made-up ride of the 19th", "missing", [], None
        ),
    ]
    assert (found["edited_outside"], found["warning"]) == (2, 2)
    assert datetime.fromisoformat(found["checked_at"]) == LATER
    # Nothing of ours waits: neither is to send until the athlete asks.
    assert (found["to_update"], found["unchanged"], found["pending"]) == (0, 4, False)
    # The status asked nothing of Intervals.icu.
    assert len(calendar.requests) == requests


def test_a_check_with_nothing_published_reads_nothing(
    api: TestClient, calendar: FakeCalendar, connections: publishing.Connections, weeks: Weeks
) -> None:
    assert checked(api) == {"looked": False, "sessions": 0, "edited_outside": 0, "warning": 0}
    assert calendar.requests == []
    assert connections.clients == 0
    assert status_of(api)["checked_at"] is None


def test_a_check_before_there_is_an_athlete_does_nothing(
    api: TestClient, calendar: FakeCalendar
) -> None:
    assert checked(api) == {"looked": False, "sessions": 0, "edited_outside": 0, "warning": 0}
    assert calendar.requests == []


def test_a_check_is_not_refused_where_writes_are_off_and_sends_no_write(
    api: TestClient,
    make_api: Callable[..., TestClient],
    calendar: FakeCalendar,
    clock: Clock,
    weeks: Weeks,
) -> None:
    run(api)
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    writes = len(calendar.writes)
    off = make_api(writes=False)
    clock.now = LATER

    found = checked(off)

    assert found == {"looked": True, "sessions": 4, "edited_outside": 1, "warning": 1}
    assert len(calendar.writes) == writes


def test_a_check_with_no_api_key_says_so(
    api: TestClient, make_api: Callable[..., TestClient], calendar: FakeCalendar, weeks: Weeks
) -> None:
    run(api)
    requests = len(calendar.requests)
    no_key = make_api(key=False)

    response = no_key.post(CHECK)

    assert (response.status_code, response.json()) == (409, {"detail": NO_KEY})
    assert len(calendar.requests) == requests


def test_a_check_that_cannot_read_is_a_502_and_stores_nothing(
    api: TestClient, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    run(api)
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    calendar.fault_every("list_events", Fault.answer(500))
    clock.now = LATER

    response = api.post(CHECK)

    assert (response.status_code, response.json()) == (502, {"detail": UNREACHABLE})
    found = status_of(api)
    assert found["outside"] == []
    # The check after the first publish read at 15:00; this one stored no time.
    assert datetime.fromisoformat(found["checked_at"]) == NOW


def test_a_check_while_a_publish_or_a_check_holds_the_lock_is_refused(
    api: TestClient, migrated_database: str, calendar: FakeCalendar, weeks: Weeks
) -> None:
    run(api)
    requests = len(calendar.requests)
    other_engine = create_engine(migrated_database)
    with other_engine.connect() as other:
        wait_for_lock(other, "intervals-publish", whose(other_engine))

        response = api.post(CHECK)

    other_engine.dispose()
    assert (response.status_code, response.json()) == (409, {"detail": ALREADY_RUNNING})
    assert len(calendar.requests) == requests


def test_the_new_routes_need_a_login(
    make_api: Callable[..., TestClient], calendar: FakeCalendar
) -> None:
    anonymous = make_api(logged_in=False)

    assert anonymous.post(CHECK).status_code == 401
    assert answer(anonymous, uuid.uuid4(), "acknowledged").status_code == 401
    assert calendar.requests == []


# --- the answers -----------------------------------------------------------------------------


def test_an_acknowledgement_keeps_the_mark_and_stops_the_warning(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, edited: Weeks
) -> None:
    requests = len(calendar.requests)
    clock.now = LATEST

    response = answer(api, edited.a, "acknowledged")

    assert response.status_code == 200, response.text
    assert response.json() == a_differs("acknowledged")
    assert drift_answer(engine, edited.a) == ("acknowledged", LATEST)
    found = status_of(api)
    assert [one["answer"] for one in found["outside"]] == ["acknowledged", None]
    assert (found["edited_outside"], found["warning"]) == (2, 1)
    assert (found["to_update"], found["pending"]) == (0, False)
    # An answer sends nothing.
    assert len(calendar.requests) == requests


def test_an_overwrite_is_counted_to_send_and_the_publish_that_sends_it_clears_the_mark(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, edited: Weeks
) -> None:
    response = answer(api, edited.b, "overwrite")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "kind": "missing",
        "fields": [],
        "answer": "overwrite",
        "takes_answer": True,
    }
    found = status_of(api)
    assert (found["to_update"], found["unchanged"], found["pending"]) == (1, 3, True)
    assert (found["edited_outside"], found["warning"]) == (2, 1)

    clock.now = LATEST
    done = run(api)

    # The 19th's event is created anew by the upsert matched on external_id: id 5005.
    assert done == counts(updated=1, unchanged=3, cannot=1, looked=True)
    (event,) = calendar.with_external_id(str(edited.b))
    assert event["id"] == FIRST_EVENT_ID + 4
    after = status_of(api)
    # The 14th's still differs, unanswered; the 19th's is ours again.
    assert [one["id"] for one in after["outside"]] == [str(edited.a)]
    assert (after["edited_outside"], after["warning"]) == (1, 1)
    assert (after["to_update"], after["pending"]) == (0, False)
    assert datetime.fromisoformat(after["checked_at"]) == LATEST


def test_each_answer_can_replace_the_other_and_the_same_answer_twice_writes_nothing(
    api: TestClient, engine: Engine, clock: Clock, edited: Weeks
) -> None:
    assert answer(api, edited.a, "acknowledged").status_code == 200
    clock.now = LATEST
    assert answer(api, edited.a, "overwrite").json() == a_differs("overwrite")
    assert drift_answer(engine, edited.a) == ("overwrite", LATEST)
    with engine.connect() as connection:
        before = connection.execute(text("select xmin::text from planned_session_drift")).all()
    clock.now = LATEST + timedelta(minutes=5)

    again = answer(api, edited.a, "overwrite")

    assert again.json() == a_differs("overwrite")
    with engine.connect() as connection:
        after = connection.execute(text("select xmin::text from planned_session_drift")).all()
    assert sorted(after) == sorted(before)
    assert drift_answer(engine, edited.a) == ("overwrite", LATEST)
    assert answer(api, edited.a, "acknowledged").json() == a_differs("acknowledged")


def test_an_answer_for_no_such_session_is_a_404(api: TestClient, edited: Weeks) -> None:
    response = answer(api, uuid.UUID("01900000-0000-7000-8000-00000000abcd"), "acknowledged")

    assert (response.status_code, response.json()) == (404, {"detail": NO_SUCH_SESSION})


def test_a_deleted_session_is_not_found_before_its_mark_is_looked_at(
    api: TestClient, engine: Engine, edited: Weeks
) -> None:
    # The 14th's has a row, and is deleted: the first refusal, not found, is answered.
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, edited.a).status = "deleted"

    response = answer(api, edited.a, "acknowledged")

    assert (response.status_code, response.json()) == (404, {"detail": NO_SUCH_SESSION})


def test_a_session_not_marked_is_refused_before_its_window_is_looked_at(
    api: TestClient, edited: Weeks
) -> None:
    # The 21st's has no row; the 27th's has none and no publish sends it: the second
    # refusal is answered for both, before the third.
    for one in (edited.c, edited.after):
        for given in ("acknowledged", "overwrite"):
            response = answer(api, one, given)

            assert (response.status_code, response.json()) == (
                409,
                {"detail": NOT_EDITED_OUTSIDE},
            )


def drift_rows(engine: Engine) -> list[tuple[str, ...]]:
    """Every stored row of `planned_session_drift` with its row version, to see that nothing
    was written."""
    with engine.connect() as connection:
        return sorted(
            tuple(row)
            for row in connection.execute(
                text(
                    "select planned_session_id::text, xmin::text, coalesce(answer, ''),"
                    " coalesce(answered_at::text, '') from planned_session_drift"
                )
            )
        )


def refused_either_answer(api: TestClient, engine: Engine, session_id: uuid.UUID) -> None:
    """Both answers to `session_id` are refused with the sentence and write nothing."""
    before = drift_rows(engine)
    for given in ("acknowledged", "overwrite"):
        response = answer(api, session_id, given)

        assert (response.status_code, response.json()) == (409, {"detail": NOT_SENT_FROM_HERE})
    assert drift_rows(engine) == before
    assert drift_answer(engine, session_id) == (None, None)


def test_neither_answer_is_taken_for_a_session_gone_by(
    api: TestClient, engine: Engine, clock: Clock, edited: Weeks
) -> None:
    clock.now = FRIDAY

    refused_either_answer(api, engine, edited.a)


def test_neither_answer_is_taken_for_a_session_skipped(
    api: TestClient, engine: Engine, edited: Weeks
) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, edited.a).status = "skipped"

    refused_either_answer(api, engine, edited.a)


def test_neither_answer_is_taken_for_a_session_of_an_earlier_plan(
    api: TestClient, engine: Engine, athlete_id: uuid.UUID, edited: Weeks
) -> None:
    # The week of the 11th generated again: the 14th's ride is of an earlier plan now.
    store_plan(
        engine,
        athlete_id,
        THIS_MONDAY,
        [easy(date(2027, 1, 16), time(9, 0), 40, "Made-up ride of the 16th")],
        made_at=LATER,
    )

    refused_either_answer(api, engine, edited.a)


def test_an_answer_that_is_not_one_of_the_two_is_refused(api: TestClient, edited: Weeks) -> None:
    assert answer(api, edited.a, "ignore").status_code == 422
    extra = api.post(f"{OUTSIDE}/{edited.a}", json={"answer": "acknowledged", "why": "made up"})
    assert extra.status_code == 422


# --- a publish, then the check ---------------------------------------------------------------


def test_a_publish_that_worked_is_not_failed_by_a_check_that_cannot_read(
    api: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    calendar.fault_every("list_events", Fault.answer(500))

    done = run(api)

    assert done == counts(created=4, cannot=1, look_failed=True)
    assert [event["external_id"] for event in calendar.events] == [
        str(weeks.a),
        str(weeks.b),
        str(weeks.c),
        str(weeks.d),
    ]
    assert status_of(api)["checked_at"] is None


def test_a_publish_that_worked_is_not_failed_by_a_rate_limit_on_the_check(
    api: TestClient, calendar: FakeCalendar, weeks: Weeks
) -> None:
    calendar.fault_every("list_events", Fault.answer(429, headers={"Retry-After": "120"}))

    assert run(api) == counts(created=4, cannot=1, look_failed=True)


# What the check is made to raise: a made-up text that must not reach the log.
BROKEN_CHECK_TEXT = "made-up text of a broken check"


def a_broken_check(*_args: object, **_kwargs: object) -> None:
    raise ValueError(BROKEN_CHECK_TEXT)


def test_a_publish_that_worked_is_not_failed_by_a_check_that_breaks(
    api: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    weeks: Weeks,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Anything else the check raises, like drift.compare's ValueError (R160).
    monkeypatch.setattr("app.api.publish.check", a_broken_check)
    caplog.set_level(logging.WARNING, logger="app.publishing")

    done = run(api)

    assert done == counts(created=4, cannot=1, look_failed=True)
    assert len(calendar.events) == 4
    for one in (weeks.a, weeks.b, weeks.c, weeks.d):
        assert publishing.published(engine, one) != publishing.NOT_PUBLISHED
    logged = [record.getMessage() for record in caplog.records if record.name == "app.publishing"]
    assert logged == ["The check after a publish failed: ValueError"]
    assert BROKEN_CHECK_TEXT not in caplog.text


def test_the_job_is_not_failed_by_a_check_that_breaks(
    make_api: Callable[..., TestClient],
    engine: Engine,
    calendar: FakeCalendar,
    weeks: Weeks,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    job = make_api(job_secret=JOB_SECRET, logged_in=False)
    monkeypatch.setattr("app.api.publish.check", a_broken_check)
    caplog.set_level(logging.WARNING, logger="app.publishing")

    response = job.post(JOB, headers=WITH_THE_SECRET)

    assert (response.status_code, response.content) == (204, b"")
    assert len(calendar.events) == 4
    assert publishing.published(engine, weeks.a) != publishing.NOT_PUBLISHED
    assert BROKEN_CHECK_TEXT not in caplog.text


def test_a_publish_with_nothing_to_look_at_says_the_look_did_not_fail(
    api: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    run(api)
    # Every session sent is skipped: the next publish only removes their events.
    with Session(engine) as session, session.begin():
        for one in (weeks.a, weeks.b, weeks.c, weeks.d):
            session.get_one(PlannedSessionRow, one).status = "skipped"
    clock.now = LATER
    requests = len(calendar.requests)

    done = run(api)

    assert done == counts(removed=4, cannot=1)
    assert (done["looked"], done["look_failed"]) == (False, False)
    # The check had nothing to read.
    assert CHECK_READ not in reads_since(calendar, requests)
    assert reads_since(calendar, requests) != []


def test_a_publish_marks_what_its_check_finds(
    api: TestClient, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    run(api)
    calendar.edit_as_the_athlete(EVENT_A, indoor=False)
    clock.now = LATER

    assert run(api) == counts(unchanged=4, cannot=1, looked=True)

    found = status_of(api)
    assert [(one["id"], one["fields"]) for one in found["outside"]] == [(str(weeks.a), ["indoor"])]
    assert datetime.fromisoformat(found["checked_at"]) == LATER


def test_the_job_checks_after_its_publish_and_still_answers_with_no_body(
    make_api: Callable[..., TestClient], calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    job = make_api(job_secret=JOB_SECRET)
    assert job.post(JOB, headers=WITH_THE_SECRET).status_code == 204
    calendar.edit_as_the_athlete(EVENT_A, name="Invented title")
    clock.now = LATER

    response = job.post(JOB, headers=WITH_THE_SECRET)

    assert (response.status_code, response.content) == (204, b"")
    found = status_of(job)
    assert [(one["id"], one["fields"]) for one in found["outside"]] == [(str(weeks.a), ["title"])]


def test_the_job_is_not_failed_by_a_check_that_cannot_read(
    make_api: Callable[..., TestClient], calendar: FakeCalendar, weeks: Weeks
) -> None:
    job = make_api(job_secret=JOB_SECRET, logged_in=False)
    calendar.fault_every("list_events", Fault.answer(500))

    response = job.post(JOB, headers=WITH_THE_SECRET)

    assert (response.status_code, response.content) == (204, b"")
    assert len(calendar.events) == 4


# --- what sessions say -----------------------------------------------------------------------


def test_the_session_page_the_weeks_and_the_calendar_say_edited_outside(
    api: TestClient, edited: Weeks
) -> None:
    assert answer(api, edited.a, "acknowledged").status_code == 200

    page = api.get(f"{SESSIONS}/{edited.a}").json()
    week = api.get("/api/v1/plan/weeks", params={"from": "2027-01-11", "to": "2027-01-17"}).json()
    month = api.get("/api/v1/calendar", params={"from": "2027-01-14", "to": "2027-01-14"}).json()

    assert page["edited_outside"] == a_differs("acknowledged")
    by_id = {one["id"]: one["edited_outside"] for one in week["weeks"][0]["sessions"]}
    assert by_id == {
        str(edited.yesterday): None,
        str(edited.a): a_differs("acknowledged"),
        str(edited.mixed): None,
    }
    (calendar_week,) = month["weeks"]
    on_the_calendar = {
        one["id"]: one["edited_outside"] for day in calendar_week["days"] for one in day["planned"]
    }
    assert on_the_calendar == by_id
    missing = api.get(f"{SESSIONS}/{edited.b}").json()["edited_outside"]
    assert missing == {"kind": "missing", "fields": [], "answer": None, "takes_answer": True}


def test_a_session_gone_by_says_it_takes_no_answer(
    api: TestClient, clock: Clock, edited: Weeks
) -> None:
    clock.now = FRIDAY

    page = api.get(f"{SESSIONS}/{edited.a}").json()

    assert page["edited_outside"] == {
        "kind": "differs",
        "fields": ["text"],
        "answer": None,
        "takes_answer": False,
    }


def test_the_status_lists_no_session_a_publish_no_longer_looks_at(
    api: TestClient, engine: Engine, clock: Clock, edited: Weeks
) -> None:
    # The 14th's is gone by on Friday; the 19th's skipped. Both rows stay stored.
    with Session(engine) as session, session.begin():
        session.get_one(PlannedSessionRow, edited.b).status = "skipped"
    clock.now = FRIDAY

    found = status_of(api)

    assert (found["outside"], found["edited_outside"], found["warning"]) == ([], 0, 0)
    with Session(engine) as session:
        stored = set(session.scalars(select(PlannedSessionDrift.planned_session_id)))
    assert stored == {edited.a, edited.b}


def test_the_status_route_is_still_the_one_read(api: TestClient) -> None:
    # The status answers without an athlete as before, with the new fields empty.
    assert api.get(STATUS).json()["outside"] == []


@pytest.mark.parametrize(
    ("language", "not_marked", "not_sent"),
    [
        (
            "pt",
            "Esse treino não está marcado como editado fora",
            "Uma publicação não envia mais esse treino, por isso ele não aceita resposta",
        ),
        (
            "es",
            "Esa sesión no está marcada como editada fuera",
            "Una publicación ya no envía esa sesión, por eso no admite respuesta",
        ),
    ],
)
def test_an_answer_is_refused_in_the_language_asked_for(
    api: TestClient, clock: Clock, edited: Weeks, language: str, not_marked: str, not_sent: str
) -> None:
    api.headers["Accept-Language"] = language

    unmarked = answer(api, edited.c, "acknowledged")
    clock.now = FRIDAY
    gone_by = answer(api, edited.a, "acknowledged")

    assert (unmarked.status_code, unmarked.json()) == (409, {"detail": not_marked})
    assert (gone_by.status_code, gone_by.json()) == (409, {"detail": not_sent})
