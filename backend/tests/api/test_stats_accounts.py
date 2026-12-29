"""The Statistics screen reads the session's athlete (spec 5.6, step D1 of stage 5).
Every number here is made up."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.db.models import Athlete, WellnessDay
from tests.accounts import TwoAccounts
from tests.api.made_up_plans import store_plan
from tests.api.test_athlete import on_a_line, ride, run
from tests.api.test_calendar import add
from tests.api.test_stats import (
    CURVE_CHECK,
    DATA_CHECK,
    FULL,
    LOAD,
    NOW,
    POWER_CURVE,
    add_compared_ride,
    add_day,
    serve_curves,
)
from tests.api.test_stats_compliance import COMPLIANCE
from tests.api.test_stats_distribution import DISTRIBUTION
from tests.api.test_stats_pace_curve import PACE_CURVE
from tests.api.test_stats_volume import VOLUME, easy
from tests.api.test_stats_wellness import WELLNESS
from tests.api.unbound import NO_KEY, connect, unbind
from tests.ingestion.fake import API_KEY

pytestmark = pytest.mark.db

NO_SERIES: dict[str, Any] = {
    "sport": "all",
    "sports": [],
    "first_day": None,
    "last_day": None,
    "days": [],
}


def the_owner_trained(two: TwoAccounts) -> None:
    """A day of the series and a ride compared with Intervals.icu's, the owner's."""
    two.app.state.clock = lambda: NOW
    with Session(two.engine) as session, session.begin():
        mine = session.get_one(Athlete, two.owner_id)
        mine.intervals_athlete_id = "i0001"
        add_day(session, mine, 0)
        add_compared_ride(session, mine, "mine", 2, curve=FULL)


def test_the_series_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)

    assert len(two.owner.get(LOAD).json()["days"]) == 1
    assert two.second.get(LOAD).json() == NO_SERIES
    unbind(two)
    assert two.second.get(LOAD).json() == NO_SERIES


def test_the_power_curve_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)

    assert [one["rides"] for one in two.owner.get(POWER_CURVE).json()["curves"]] == [1, 0, 1]
    theirs = two.second.get(POWER_CURVE).json()
    assert [(one["rides"], one["points"]) for one in theirs["curves"]] == [(0, [])] * 3
    unbind(two)
    assert two.second.get(POWER_CURVE).json() == {"today": None, "curves": []}


def test_the_critical_power_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)
    with Session(two.engine) as session:
        mine = session.get_one(Athlete, two.owner_id)
        ride(two.engine, mine, "2026-11-20", {300: 300.0, 600: 270.0, 900: 260.0})

    assert two.owner.get(POWER_CURVE).json()["critical_power"]["fit"] is not None
    theirs = two.second.get(POWER_CURVE).json()["critical_power"]
    assert theirs["fit"] is None
    assert theirs["no_fit"] is not None


def test_the_pace_curve_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)
    with Session(two.engine) as session:
        mine = session.get_one(Athlete, two.owner_id)
        theirs = session.get_one(Athlete, two.second_id)
        run(two.engine, mine, "2026-11-20", on_a_line(4.0, 200.0))
        run(two.engine, theirs, "2026-11-21", {180: 700.0})

    def read(body: Any) -> list[tuple[int, list[str]]]:
        return [
            (one["runs"], sorted({point["day"] for point in one["flat"]})) for one in body["curves"]
        ]

    mine_read, theirs_read = (one.get(PACE_CURVE).json() for one in (two.owner, two.second))
    assert read(mine_read) == [(1, ["2026-11-20"]), (0, []), (1, ["2026-11-20"])]
    assert read(theirs_read) == [(1, ["2026-11-21"]), (0, []), (1, ["2026-11-21"])]
    assert mine_read["critical_speed"]["fit"]["pace"] == 250
    assert theirs_read["critical_speed"]["no_fit"] == "too_few_durations"
    unbind(two)
    nothing = two.second.get(PACE_CURVE).json()
    assert (nothing["today"], nothing["curves"], nothing["critical_speed"]) == (None, [], None)


def test_the_volume_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)
    # The week that holds today is planned, for the owner alone.
    ride = easy(NOW.date(), 3600, 40.0)
    store_plan(two.engine, two.owner_id, NOW.date(), [ride], made_at=NOW)

    mine = two.owner.get(VOLUME).json()
    assert mine["sports"] == ["bike"]
    assert sum(week["activities"] for week in mine["weeks"]) == 1
    assert mine["weeks"][-1]["planned"] == {"sessions": 1, "seconds": 3600, "load": 40.0}

    theirs = two.second.get(VOLUME).json()
    assert (theirs["today"], theirs["sports"]) == (mine["today"], [])
    assert [week["activities"] for week in theirs["weeks"]] == [0] * 12
    assert [week["planned"] for week in theirs["weeks"]] == [None] * 12
    unbind(two)
    assert two.second.get(VOLUME).json() == {"today": None, "sports": [], "weeks": []}


def test_the_strength_of_the_volume_is_the_accounts_own(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW
    with Session(two.engine) as session:
        mine = session.get_one(Athlete, two.owner_id)
        theirs = session.get_one(Athlete, two.second_id)
        for athlete, kind in ((mine, "WeightTraining"), (theirs, "Pilates")):
            add(two.engine, athlete, NOW.date(), sport="other", type=kind, moving_seconds=1800)

    assert two.owner.get(VOLUME).json()["sports"] == ["strength"]
    assert two.second.get(VOLUME).json()["sports"] == ["other"]


def test_the_compliance_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)
    # The week before the one that holds today was planned, for the owner alone: the ride
    # she did on its Saturday, and one on its Monday.
    monday = NOW.date() - timedelta(days=7)
    rides = [easy(NOW.date() - timedelta(days=ago), 2160, 60.0) for ago in (7, 2)]
    store_plan(two.engine, two.owner_id, monday, rides, made_at=NOW)

    mine = two.owner.get(COMPLIANCE).json()
    counted = mine["weeks"][-2]["sessions"]
    assert (counted["planned"], counted["done_as_planned"], counted["missed"]) == (2, 1, 1)

    theirs = two.second.get(COMPLIANCE).json()
    assert theirs["today"] == mine["today"]
    assert [week["sessions"] for week in theirs["weeks"]] == [None] * 12
    unbind(two)
    assert two.second.get(COMPLIANCE).json() == {"today": None, "weeks": []}


def test_the_distribution_is_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)
    # The week that holds today is planned, for the owner alone.
    ride = easy(NOW.date(), 3600, 40.0)
    store_plan(two.engine, two.owner_id, NOW.date(), [ride], made_at=NOW)

    mine = two.owner.get(DISTRIBUTION).json()
    assert mine["sports"] == ["bike"]
    assert mine["weeks"][-1]["planned"][0]["seconds"] == 3600
    assert mine["weeks"][-1]["aim"] is not None

    theirs = two.second.get(DISTRIBUTION).json()
    assert (theirs["today"], theirs["sports"]) == (mine["today"], [])
    for week in theirs["weeks"]:
        for held in (week, week["four_weeks"]):
            assert [one["of_seconds"] for one in held["power_pace"]["scopes"]] == [0]
            assert [one["of_seconds"] for one in held["heart_rate"]["scopes"]] == [0]
            assert (held["planned"], held["aim"]) == ([], None)
    unbind(two)
    nothing = two.second.get(DISTRIBUTION).json()
    assert (nothing["today"], nothing["sports"], nothing["weeks"]) == (None, [], [])


def test_the_wellness_days_are_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)
    with Session(two.engine) as session, session.begin():
        for athlete_id, resting_hr in ((two.owner_id, 48), (two.second_id, 61)):
            session.add(
                WellnessDay(
                    athlete_id=athlete_id, local_date=NOW.date(), resting_hr=resting_hr, hrv=60.0
                )
            )

    def recorded(body: Any) -> list[float]:
        return [one["resting_hr"]["value"] for one in body["days"] if one["resting_hr"]["value"]]

    mine = two.owner.get(WELLNESS).json()
    theirs = two.second.get(WELLNESS).json()
    assert (recorded(mine), recorded(theirs)) == ([48], [61])
    unbind(two)
    nothing = two.second.get(WELLNESS).json()
    assert (nothing["today"], nothing["days"]) == (None, [])


def test_the_data_check_compares_the_accounts_own(two: TwoAccounts) -> None:
    the_owner_trained(two)

    mine = two.owner.get(DATA_CHECK).json()
    assert [one["intervals_id"] for one in mine["rides"]["rides"]] == ["mine"]
    assert mine["load_sources"]["total"] == 1

    def nothing_of_it() -> None:
        theirs = two.second.get(DATA_CHECK).json()
        assert theirs["load_sources"] == {"ours": 0, "total": 0}
        assert theirs["daily"]["days"] == []
        assert theirs["rides"]["rides"] == []
        assert theirs["runs_and_swims"]["activities"] == []
        assert theirs["grade_adjusted_pace"]["runs"] == []
        assert theirs["heart_rate"]["activities"] == []
        assert theirs["heart_rate"]["weighting_set"] is False

    nothing_of_it()
    unbind(two)
    nothing_of_it()


def test_only_the_owners_account_asks_for_intervals_icus_curves(
    make_two: Callable[..., TwoAccounts],
) -> None:
    two = make_two(intervals_api_key=API_KEY)
    server = connect(two)
    the_owner_trained(two)

    # With no ride to compare it answers as before the first sync, and asks nobody.
    empty = two.second.get(CURVE_CHECK)
    assert empty.status_code == 200
    assert [one["rides_compared"] for one in empty.json()["durations"]] == [0] * 5
    # With one of its own it is refused: the key is not its athlete's.
    with Session(two.engine) as session, session.begin():
        theirs = session.get_one(Athlete, two.second_id)
        add_compared_ride(session, theirs, "theirs", 3, curve=FULL)
    refused = two.second.get(CURVE_CHECK)
    assert (refused.status_code, refused.json()) == (409, NO_KEY)
    unbind(two)
    assert two.second.get(CURVE_CHECK).json() == empty.json()
    assert server.requests == []

    serve_curves(server, ("mine", [700, 400, 300, 250, 200]))
    mine = two.owner.get(CURVE_CHECK).json()
    assert mine["durations"][0]["rides_compared"] == 1
