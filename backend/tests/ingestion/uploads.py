"""An activity as an uploaded file leaves it, for tests of what must pass it over. Made up."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete
from app.ingestion.origin import FILE

ORIGIN_ID = f"{'0123456789abcdef' * 4}:1"


def add_upload(engine: Engine, **values: Any) -> uuid.UUID:
    """Store one upload of 21 November for the one athlete there is, and give its id."""
    upload: dict[str, Any] = {
        "origin": FILE,
        "origin_id": ORIGIN_ID,
        "sport": "bike",
        "type": "Ride",
        "start_time": datetime(2026, 11, 21, 18, 0, tzinfo=UTC),
        "local_date": date(2026, 11, 21),
        "raw": {},
        **values,
    }
    with Session(engine) as session, session.begin():
        stored = Activity(athlete_id=session.scalars(select(Athlete.id)).one(), **upload)
        session.add(stored)
        session.flush()
        return stored.id
