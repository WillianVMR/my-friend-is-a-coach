"""The planned sessions done as planned, by week (spec 4.3). Every value here is made up."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.db.models import Athlete
from tests.api import test_calendar, test_matched
from tests.api.made_up_plans import edited, store_plan
from tests.api.test_calendar import CALENDAR
from tests.api.test_matched import made, ride
from tests.api.test_stats_volume import NONE_MARKED

pytestmark = pytest.mark.db

# The application on a real database at noon on Tuesday 1 December 2026, with nobody and
# with the athlete logged in, as the tests of the match have it.
anonymous = test_calendar.anonymous
api = test_matched.api
athlete = test_matched.athlete

COMPLIANCE = "/api/v1/stats/compliance"

# The made-up week of the match's tests, over by today: `made` and `ride` name a day by
# how many it is after this Monday. The week that holds today begins on its day 7.
MONDAY = test_matched.MON
THIS_MONDAY = date(2026, 11, 30)

MADE_AT = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)

NOTHING = {
    "planned": 0,
    "done_as_planned": 0,
    "partial": 0,
    "exceeded": 0,
    "missed": 0,
    "open": 0,
    "judged": 0,
    "share": None,
}


def counts(share: float | None, **others: int) -> dict[str, Any]:
    """The counts of an answer, zero for those not given."""
    return {**NOTHING, **others, "share": share}


def compliance(api: TestClient, weeks: int | None = None) -> dict[str, Any]:
    response = api.get(COMPLIANCE, params={} if weeks is None else {"weeks": weeks})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


# --- asking -----------------------------------------------------------------------------------


def test_nobody_logged_in_is_refused(anonymous: TestClient) -> None:
    assert anonymous.get(COMPLIANCE).status_code == 401


def test_no_athlete_answers_no_weeks(api: TestClient) -> None:
    assert compliance(api) == {"today": None, "weeks": []}


@pytest.mark.parametrize("weeks", [0, 53])
def test_weeks_out_of_range_is_refused(api: TestClient, athlete: Athlete, weeks: int) -> None:
    assert api.get(COMPLIANCE, params={"weeks": weeks}).status_code == 422


def test_twelve_weeks_are_answered_unless_asked_otherwise(
    api: TestClient, athlete: Athlete
) -> None:
    assert len(compliance(api)["weeks"]) == 12


def test_the_weeks_answered_end_with_this_week(api: TestClient, athlete: Athlete) -> None:
    body = compliance(api, 3)

    assert body["today"] == "2026-12-01"
    assert [(week["first_day"], week["last_day"], week["under_way"]) for week in body["weeks"]] == [
        ("2026-11-16", "2026-11-22", False),
        ("2026-11-23", "2026-11-29", False),
        ("2026-11-30", "2026-12-06", True),
    ]


def test_a_year_on_a_short_history(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    store_plan(
        engine,
        athlete.id,
        MONDAY,
        [made(0, "07:00", "Easy ride", 3600, 50.0, "bike")],
        made_at=MADE_AT,
    )

    weeks = compliance(api, 52)["weeks"]

    assert len(weeks) == 52
    assert weeks[0]["first_day"] == "2025-12-08"
    nothing = {"sessions": None, "key": None, "unplanned": 0, "marked": NONE_MARKED}
    for week in weeks[:50]:
        assert {name: week[name] for name in nothing} == nothing
        assert week["four_weeks"] == nothing
    assert weeks[50]["sessions"] == counts(0.0, planned=1, missed=1, judged=1)


# --- a week -----------------------------------------------------------------------------------


def test_compliance_counts_what_the_calendar_marks(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Two rides done as planned, a run and a ride partial, a ride exceeded, a swim missed, a
    # run whose activity has neither time nor load, a run skipped, and a swim unplanned: the
    # module's docstring says each.
    week = test_matched.Week(engine, athlete)
    for one in (week.tue, week.sat, week.sun):
        edited(engine, one, is_key=True, reason="key")

    (mine, now) = compliance(api, 2)["weeks"]

    assert mine["sessions"] == counts(
        0.333333, planned=7, done_as_planned=2, partial=2, exceeded=1, missed=1, open=1, judged=6
    )
    assert mine["key"] == counts(
        0.333333, planned=3, done_as_planned=1, partial=1, missed=1, judged=3
    )
    assert mine["unplanned"] == 1
    calendar = api.get(CALENDAR, params={"from": "2026-11-23", "to": "2026-11-23"}).json()
    assert mine["sessions"]["missed"] == len(calendar["missed"])
    assert mine["unplanned"] == len(calendar["unplanned"])
    for kind in ("done_as_planned", "partial", "exceeded"):
        marked = [one for one in calendar["matches"] if one["kind"] == kind]
        assert mine["sessions"][kind] == len(marked), kind
    # The ride of Monday the 30th carried out Sunday's session, and counts in no other week.
    assert (now["sessions"], now["key"], now["unplanned"]) == (None, None, 0)


def test_a_week_with_no_plan_answers_null(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(engine, athlete, 0, "10:00", moving_seconds=3600, intervals_load=50)

    week = compliance(api, 2)["weeks"][0]

    assert week == {
        "first_day": "2026-11-23",
        "last_day": "2026-11-29",
        "under_way": False,
        "sessions": None,
        "key": None,
        "unplanned": 0,
        "marked": NONE_MARKED,
        "four_weeks": {"sessions": None, "key": None, "unplanned": 0, "marked": NONE_MARKED},
    }


def test_a_generated_week_with_every_session_removed_is_zeros(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    (removed,) = store_plan(
        engine,
        athlete.id,
        MONDAY,
        [made(0, "07:00", "Easy ride", 3600, 50.0, "bike")],
        made_at=MADE_AT,
    )
    edited(engine, removed, status="deleted", origin="manual")
    ride(engine, athlete, 0, "10:00", moving_seconds=3600, intervals_load=50)

    week = compliance(api, 2)["weeks"][0]

    assert (week["sessions"], week["key"], week["unplanned"]) == (NOTHING, NOTHING, 1)


def test_today_s_session_is_open_and_in_no_share(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Monday's ride was done; today is Tuesday, and its ride and Thursday's are not yet.
    store_plan(
        engine,
        athlete.id,
        THIS_MONDAY,
        [
            made(7, "07:00", "Easy ride", 3600, 50.0, "bike"),
            made(8, "18:00", "Easy ride", 3600, 50.0, "bike"),
            made(10, "07:00", "Easy ride", 3600, 50.0, "bike"),
        ],
        made_at=MADE_AT,
    )
    ride(engine, athlete, 7, "10:00", moving_seconds=3600, intervals_load=50)

    week = compliance(api, 1)["weeks"][0]

    assert week["under_way"] is True
    assert week["sessions"] == counts(1.0, planned=3, done_as_planned=1, open=2, judged=1)


def test_the_share_is_rounded_as_a_ratio(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    store_plan(
        engine,
        athlete.id,
        MONDAY,
        [made(at, "07:00", "Easy ride", 3600, 50.0, "bike") for at in (0, 3, 6)],
        made_at=MADE_AT,
    )
    ride(engine, athlete, 0, "10:00", moving_seconds=3600, intervals_load=50)

    week = compliance(api, 2)["weeks"][0]

    assert week["sessions"] == counts(0.333333, planned=3, done_as_planned=1, missed=2, judged=3)
    assert week["four_weeks"]["sessions"]["share"] == 0.333333


# --- the weeks before those answered ----------------------------------------------------------


def test_four_weeks_reach_before_the_first_week_answered(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # One week answered, from Monday the 30th. The farthest read is three weeks before it,
    # from the 9th, and the week from the 2nd is one too far.
    for monday, at in ((date(2026, 11, 2), -21), (date(2026, 11, 9), -14), (MONDAY, 0)):
        store_plan(
            engine,
            athlete.id,
            monday,
            [
                made(at, "07:00", "Easy ride", 3600, 50.0, "bike"),
                made(at + 3, "07:00", "Easy ride", 3600, 50.0, "bike"),
            ],
            made_at=MADE_AT,
        )
    # Both of the first week read, one of the last one, and a swim nobody planned.
    for at in (-14, -11, 0):
        ride(engine, athlete, at, "10:00", moving_seconds=3600, intervals_load=50)
    ride(engine, athlete, -12, "10:00", sport="swim", type="Swim", moving_seconds=1800)

    (week,) = compliance(api, 1)["weeks"]

    assert (week["sessions"], week["key"], week["unplanned"]) == (None, None, 0)
    assert week["four_weeks"] == {
        "sessions": counts(0.75, planned=4, done_as_planned=3, missed=1, judged=4),
        "key": NOTHING,
        "unplanned": 1,
        "marked": NONE_MARKED,
    }
