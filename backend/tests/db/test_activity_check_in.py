"""The table of the check-ins (spec 6). Every answer here is made up."""

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.athlete.check_in import (
    CARBS_MAX,
    CARBS_MIN,
    EFFORT_MAX,
    EFFORT_MIN,
    FEELS,
    GUT_MAX,
    GUT_MIN,
    REASONS,
)
from app.db.models import Activity, ActivityCheckIn
from tests.db.test_activity_flag import an_activity

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 21, 18, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "values",
    [
        *({"effort": effort} for effort in (EFFORT_MIN, EFFORT_MAX)),
        *({"feel": feel} for feel in FEELS),
        {"reasons": list(REASONS)},
        *({"carbs_g": grams} for grams in (CARBS_MIN, CARBS_MAX)),
        *({"gut": gut} for gut in (GUT_MIN, GUT_MAX)),
        # That a row says anything at all is the application's rule, not the table's.
        {},
    ],
)
def test_the_table_takes_every_word_the_application_offers(
    engine: Engine, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(ActivityCheckIn(activity_id=activity.id, answered_at=NOW, **values))

    with Session(engine) as session:
        stored = session.scalars(select(ActivityCheckIn)).one()
        nothing: dict[str, Any] = {
            "effort": None,
            "feel": None,
            "reasons": [],
            "carbs_g": None,
            "gut": None,
        }
        assert nothing | values == {
            "effort": stored.effort,
            "feel": stored.feel,
            "reasons": stored.reasons,
            "carbs_g": stored.carbs_g,
            "gut": stored.gut,
        }


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"effort": EFFORT_MIN - 1}, "ck_activity_check_in_effort"),
        ({"effort": EFFORT_MAX + 1}, "ck_activity_check_in_effort"),
        ({"feel": "made up"}, "ck_activity_check_in_feel"),
        ({"reasons": ["heat", "made up"]}, "ck_activity_check_in_reasons"),
        ({"carbs_g": CARBS_MIN - 1}, "ck_activity_check_in_carbs_g"),
        ({"carbs_g": CARBS_MAX + 1}, "ck_activity_check_in_carbs_g"),
        ({"gut": GUT_MIN - 1}, "ck_activity_check_in_gut"),
        ({"gut": GUT_MAX + 1}, "ck_activity_check_in_gut"),
    ],
)
def test_the_table_refuses_any_other(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        activity = an_activity(session)
        session.add(ActivityCheckIn(activity_id=activity.id, answered_at=NOW, **values))
        with pytest.raises(IntegrityError, match=constraint):
            session.flush()


def test_a_check_in_goes_with_its_activity(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(ActivityCheckIn(activity_id=activity.id, effort=5, answered_at=NOW))
        session.flush()
        session.execute(delete(Activity))
        assert session.scalar(select(func.count()).select_from(ActivityCheckIn)) == 0
