"""What the coach is given of what the athlete said of a workout (spec 4.1 and 15.3): from
`get_activity` alone the effort, the feel and the reasons, and nothing else of the check-in.
A weekly report's outcome `rated_hard` is `test_check_in_rule.py`'s, and what was taken is
`test_fuel_log.py`'s too. Every activity and answer here is made up."""

import typing
import uuid
from datetime import UTC, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.activities import NOT_FOUND
from app.api.check_in import CheckIn, FuelAnswer, FuelGroup, RatingAnswer, RatingGroup
from app.api.plan import FuelSaid
from app.chat.tools import TOOLS
from app.chat.tools.activity import GET_ACTIVITY, ActivityResult, CheckInSaid
from app.chat.tools.adaptation_report import GET_ADAPTATION_REPORT
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.week import GET_WEEK
from app.db.models import Activity, ActivityCheckIn
from app.methodology.loader import Installed
from tests.accounts import second_athlete
from tests.adaptation.test_report_store import MONDAY as REPORTED
from tests.adaptation.test_report_store import TUESDAY, an_athlete, run
from tests.adaptation.test_weekly_reads import SHORT, a_week, key, ridden
from tests.api.made_up_plans import Made, ftp_step, store_plan
from tests.chat.tools.test_every_tool import every_field, models_below
from tests.chat.tools.world import (
    LAST_MONDAY,
    RIDE_DAY,
    Rows,
    add,
    call,
    every_row,
    keys_and_values,
    read,
    refusal,
)

SAID = {"check_in", "effort", "feel", "reasons"}
AT = datetime(2027, 1, 12, 12, 0, tzinfo=UTC)


# --- the models -------------------------------------------------------------------------------


def test_only_get_activity_has_a_field_of_what_the_athlete_said() -> None:
    assert [path for path in every_field() if path.rsplit(".", 1)[-1] in SAID] == [
        "get_activity.check_in",
        "get_activity.check_in.effort",
        "get_activity.check_in.feel",
        "get_activity.check_in.reasons",
    ]


def test_what_get_activity_gives_of_a_check_in_is_three_fields() -> None:
    assert list(CheckInSaid.model_fields) == ["effort", "feel", "reasons"]
    assert ActivityResult.model_fields["check_in"].annotation == CheckInSaid | None


def test_no_tool_has_a_field_of_the_rest_of_the_check_in() -> None:
    """Neither what was taken, nor when it was answered, nor what the page's form says."""
    theirs = set(models_below(CheckIn))
    assert theirs == {CheckIn, RatingGroup, RatingAnswer, FuelGroup, FuelAnswer, FuelSaid}

    for name, tool in TOOLS.items():
        assert not theirs & set(models_below(typing.get_type_hints(tool.run)["return"])), name
    paths = every_field()
    assert not {path.rsplit(".", 1)[-1] for path in paths} & {
        *("carbs_g", "gut", "fuel"),
        *("answered_at", "not_asked", "groups", "rating"),
    }
    # Other tools have a state and changes of other things; an activity has neither.
    assert not {"get_activity.state", "get_activity.changes"} & set(paths)
    assert not [path for path in paths if path.startswith("get_activity.check_in.state")]


# --- on stored rows ---------------------------------------------------------------------------


def said(engine: Engine, activity_id: uuid.UUID, at: datetime = AT, **values: Any) -> None:
    """A row as the athlete's answer left it."""
    with Session(engine) as session, session.begin():
        session.add(ActivityCheckIn(activity_id=activity_id, answered_at=at, **values))


def told(engine: Engine, installed: Installed, rows: Rows, activity_id: uuid.UUID) -> Any:
    arguments = {"activity_id": str(activity_id)}
    return call(engine, installed, rows.athlete_id, GET_ACTIVITY, arguments)


def with_a_copy(engine: Engine, rows: Rows) -> uuid.UUID:
    """A copy of the made-up ride, set aside; its id."""
    group = uuid.uuid7()
    with Session(engine) as session, session.begin():
        session.execute(
            update(Activity).where(Activity.id == rows.ride_id).values(dedup_group_id=group)
        )
    return add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "10:01",
        intervals_id="i7770010",
        sport="bike",
        type="Ride",
        is_canonical=False,
        dedup_group_id=group,
    )


@pytest.mark.db
@pytest.mark.parametrize(
    "answer",
    [
        {"effort": 9, "feel": "weak", "reasons": ["slept_badly", "tired"]},
        {"effort": 3},
        {"feel": "strong"},
        {"effort": 7, "feel": "poor", "reasons": ["heat"], "carbs_g": 1777, "gut": 6},
    ],
)
def test_an_answered_workout_gives_what_its_page_reads(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    answer: dict[str, Any],
) -> None:
    before = told(engine, installed, rows, rows.ride_id)
    said(engine, rows.ride_id, **answer)
    stored = every_row(engine)

    after = told(engine, installed, rows, rows.ride_id)

    assert every_row(engine) == stored
    page = read(api, f"/api/v1/activities/{rows.ride_id}/check-in")["rating"]["answer"]
    assert (before["check_in"], after["check_in"]) == (None, page)
    assert set(page) == {"effort", "feel", "reasons"}
    assert {name: page[name] for name in ("effort", "feel")} == {
        "effort": answer.get("effort"),
        "feel": answer.get("feel"),
    }
    assert sorted(page["reasons"]) == sorted(answer.get("reasons", []))
    # Nothing else of the activity is told otherwise.
    assert after | {"check_in": None} == before


@pytest.mark.db
def test_a_workout_with_what_was_taken_alone_gives_none(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    said(engine, rows.ride_id, carbs_g=1777, gut=6)

    assert told(engine, installed, rows, rows.ride_id)["check_in"] is None


@pytest.mark.db
def test_an_answer_of_a_copy_is_given_on_the_recording_that_counts(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    copy = with_a_copy(engine, rows)
    said(engine, copy, effort=8, feel="poor", reasons=["heat"])

    assert told(engine, installed, rows, rows.ride_id)["check_in"] == {
        "effort": 8,
        "feel": "poor",
        "reasons": ["heat"],
    }
    # The copy set aside gives none, as its page reads none, its own answer or not.
    set_aside = told(engine, installed, rows, copy)
    assert (set_aside["counts"], set_aside["check_in"]) == (False, None)
    assert read(api, f"/api/v1/activities/{copy}/check-in")["rating"]["answer"] is None

    # An answer of its own comes first, though older.
    said(engine, rows.ride_id, datetime(2027, 1, 12, 11, 0, tzinfo=UTC), effort=4)
    assert told(engine, installed, rows, rows.ride_id)["check_in"]["effort"] == 4


@pytest.mark.db
def test_another_athletes_answered_activity_is_not_found(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    second = second_athlete(engine, rows.athlete_id)
    theirs = add(
        engine, second, RIDE_DAY, "10:00", intervals_id="i7770011", sport="bike", type="Ride"
    )
    said(engine, theirs, effort=9, feel="weak", reasons=["ill"])
    asked = {"activity_id": str(theirs)}

    assert refusal(engine, installed, rows.athlete_id, GET_ACTIVITY, asked) == NOT_FOUND
    given = call(engine, installed, second, GET_ACTIVITY, asked)
    assert given["check_in"] == {"effort": 9, "feel": "weak", "reasons": ["ill"]}


@pytest.mark.db
def test_the_week_and_the_planned_session_give_nothing_of_an_answer(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    step = ftp_step("work", 3600, (0.56, 0.75), (140, 188))
    (planned,) = store_plan(
        engine,
        rows.athlete_id,
        LAST_MONDAY,
        [Made(RIDE_DAY, time(7, 0), "A made-up ride", 60.0, step)],
        made_at=datetime(2027, 1, 10, 12, 0, tzinfo=UTC),
    )

    def others() -> list[Any]:
        return [
            call(engine, installed, rows.athlete_id, GET_WEEK, {"day": RIDE_DAY.isoformat()}),
            call(
                engine,
                installed,
                rows.athlete_id,
                GET_PLANNED_SESSION,
                {"session_id": str(planned)},
            ),
        ]

    before = others()
    said(engine, rows.ride_id, effort=9, feel="weak", reasons=["slept_badly", "ill"])

    # Both tell of the ride, and each what it did before it was answered.
    assert all(str(rows.ride_id) in [value for _, value in keys_and_values(one)] for one in before)
    assert others() == before


@pytest.mark.db
def test_a_report_made_after_an_answer_gives_nothing_of_it(
    engine: Engine, installed: Installed
) -> None:
    """An effort below 9, which the weekly rules pass over; `test_check_in_rule.py` holds the
    others."""
    athlete = an_athlete(engine)
    a_week(engine, athlete, REPORTED, (key(TUESDAY, level=1), SHORT))
    ride = ridden(engine, athlete, TUESDAY)
    said(engine, ride, effort=8, feel="weak", reasons=["slept_badly", "ill"])
    run(engine)

    report = call(engine, installed, athlete.id, GET_ADAPTATION_REPORT, {"week": None})

    found = list(keys_and_values(report))
    assert str(ride) in [value for _, value in found]
    assert not {name for name, _ in found} & SAID
    assert not {value for _, value in found if isinstance(value, str)} & {
        *("weak", "slept_badly", "ill", "rated_hard"),
    }
