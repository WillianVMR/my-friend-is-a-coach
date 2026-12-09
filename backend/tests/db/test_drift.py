"""What the check for outside edits stores (spec 14.4, migration 0027; step 21 of stage 3).

Every value here is made up: the session, the hash, the times.
"""

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import CheckConstraint, Engine, delete, inspect, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Athlete, PlannedSession, PlannedSessionDrift, PublishCheck
from tests.db.test_plan import a_session, a_stored_week, an_athlete, assert_check, refused

pytestmark = pytest.mark.db

FOUND_HASH = "abcdef0123456789" * 4
FOUND_AT = datetime(2027, 2, 1, 8, 0, tzinfo=UTC)
ANSWERED_AT = datetime(2027, 2, 1, 9, 30, tzinfo=UTC)

DIFFERS: dict[str, Any] = {
    "kind": "differs",
    "fields": ["start", "text"],
    "remote_hash": FOUND_HASH,
}
MISSING: dict[str, Any] = {"kind": "missing", "fields": [], "remote_hash": None}
TABLES = ("planned_session_drift", "publish_check")


def a_drift(session: Session, **values: Any) -> PlannedSessionDrift:
    stored = a_session(a_stored_week(session))
    session.add(stored)
    session.flush()
    values = {**DIFFERS, "found_at": FOUND_AT, **values}
    drift = PlannedSessionDrift(planned_session_id=stored.id, **values)
    session.add(drift)
    return drift


def test_the_migrated_tables_hold_the_checks_the_models_name(engine: Engine) -> None:
    inspector = inspect(engine)
    for name in TABLES:
        in_the_models = {
            str(one.name)
            for one in Base.metadata.tables[name].constraints
            if isinstance(one, CheckConstraint)
        }
        in_the_database = {one["name"] for one in inspector.get_check_constraints(name)}
        assert in_the_database == in_the_models, name


@pytest.mark.parametrize(
    "values",
    [
        DIFFERS,
        MISSING,
        {**DIFFERS, "answer": "acknowledged", "answered_at": ANSWERED_AT},
        {**MISSING, "answer": "overwrite", "answered_at": ANSWERED_AT},
    ],
)
def test_what_was_found_is_stored_and_read_back(engine: Engine, values: dict[str, Any]) -> None:
    with Session(engine) as session, session.begin():
        a_drift(session, **values)

    with Session(engine) as session:
        stored = session.scalars(select(PlannedSessionDrift)).one()

    assert (
        stored.kind,
        stored.fields,
        stored.remote_hash,
        stored.found_at,
        stored.answer,
        stored.answered_at,
    ) == (
        values["kind"],
        values["fields"],
        values["remote_hash"],
        FOUND_AT,
        values.get("answer"),
        values.get("answered_at"),
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"kind": "moved"}, "ck_planned_session_drift_kind"),
        ({**MISSING, "kind": "differs"}, "ck_planned_session_drift_fields"),
        ({**MISSING, "fields": ["text"]}, "ck_planned_session_drift_fields"),
        ({"fields": {"text": True}}, "ck_planned_session_drift_fields"),
        ({**MISSING, "remote_hash": FOUND_HASH}, "ck_planned_session_drift_remote_hash"),
        ({"remote_hash": None}, "ck_planned_session_drift_remote_hash"),
        (
            {"answer": "ignored", "answered_at": ANSWERED_AT},
            "ck_planned_session_drift_answer",
        ),
        ({"answer": "acknowledged"}, "ck_planned_session_drift_answered_at"),
        ({"answered_at": ANSWERED_AT}, "ck_planned_session_drift_answered_at"),
    ],
)
def test_what_cannot_be_found_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        a_drift(session, **values)

        assert_check(refused(session), constraint)


def test_removing_the_session_removes_what_was_found(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        a_drift(session)
    with Session(engine) as session, session.begin():
        session.execute(delete(PlannedSession))

    with Session(engine) as session:
        assert session.scalars(select(PlannedSessionDrift)).all() == []


def test_removing_the_athlete_removes_what_was_found_and_when_it_was_read(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        a_drift(session)
        (athlete_id,) = session.scalars(select(Athlete.id)).all()
        session.add(PublishCheck(athlete_id=athlete_id, checked_at=FOUND_AT))
    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalars(select(PlannedSessionDrift)).all() == []
        assert session.scalars(select(PublishCheck)).all() == []


def test_when_the_calendar_was_last_read_is_one_row_an_athlete(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
        session.add(PublishCheck(athlete_id=athlete_id, checked_at=FOUND_AT))

    with Session(engine) as session:
        stored = session.scalars(select(PublishCheck)).one()
        assert (stored.athlete_id, stored.checked_at) == (athlete_id, FOUND_AT)
    assert inspect(engine).get_pk_constraint("publish_check")["constrained_columns"] == [
        "athlete_id"
    ]
