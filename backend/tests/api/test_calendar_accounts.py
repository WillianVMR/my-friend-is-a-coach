"""The Calendar is the session's athlete's (spec 5.6, step D1 of stage 5).
Everything here is made up."""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy.orm import Session

from app.db.models import Athlete, DailyLoad, Goal, WellnessDay
from tests.accounts import TwoAccounts
from tests.api.made_up_plans import Made, ftp_step, store_plan
from tests.api.test_calendar import CALENDAR, NOW, THE_WEEK, add
from tests.api.unbound import unbind

pytestmark = pytest.mark.db

MONDAY = date(2026, 11, 30)
TODAY = date(2026, 12, 1)
THIS_WEEK = {"from": "2026-12-01", "to": "2026-12-01"}


def test_a_week_holds_the_accounts_own_and_nothing_of_the_others(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW
    nothing = two.second.get(CALENDAR, params=THIS_WEEK).json()
    with Session(two.engine, expire_on_commit=False) as session, session.begin():
        mine = session.get_one(Athlete, two.owner_id)
        session.add(
            DailyLoad(
                athlete_id=mine.id,
                local_date=TODAY,
                sport="all",
                load=50.0,
                fitness_load=50.0,
                fitness=40.0,
                fatigue=45.0,
                form=-5.0,
            )
        )
        session.add(
            Goal(
                athlete_id=mine.id,
                type="event",
                name="A made-up race",
                priority="A",
                discipline="cycling",
                sports=["bike"],
                distance_m=90_000,
                event_date=TODAY + timedelta(days=2),
                status="active",
            )
        )
        for back in range(30):
            session.add(
                WellnessDay(
                    athlete_id=mine.id,
                    local_date=TODAY - timedelta(days=back),
                    hrv=60.0,
                    resting_hr=50,
                    sleep_seconds=27000,
                )
            )
    add(two.engine, mine, TODAY, ours=50.0)
    step = ftp_step("work", 3600, (0.6, 0.7), (150, 175))
    store_plan(
        two.engine,
        two.owner_id,
        MONDAY,
        [Made(TODAY, time(7), "Made-up easy ride", 40.0, step)],
        made_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
    )

    (week,) = two.owner.get(CALENDAR, params=THIS_WEEK).json()["weeks"]
    assert (week["summary"]["activities"], week["summary"]["fitness"]) == (1, 40.0)
    assert week["planned"]["sessions"] == 1
    assert week["days"][3]["events"][0]["name"] == "A made-up race"

    theirs = two.second.get(CALENDAR, params=THIS_WEEK).json()
    assert theirs == nothing
    (week,) = theirs["weeks"]
    assert (week["summary"]["activities"], week["summary"]["fitness"]) == (0, None)
    assert week["planned"] is None
    assert all(not day["events"] and not day["activities"] for day in week["days"])
    assert theirs["series_last_day"] is None
    assert theirs["readiness"]["state"] == "no_recent_data"


def test_an_account_with_no_athlete_gets_the_calendar_of_before_the_first_sync(
    two: TwoAccounts,
) -> None:
    unbind(two)

    response = two.second.get(CALENDAR, params=THE_WEEK)

    assert response.status_code == 200
    assert response.json() == {
        "timezone": None,
        "today": None,
        "series_last_day": None,
        "weeks": [],
        "matches": [],
        "missed": [],
        "unplanned": [],
        "readiness": None,
    }
