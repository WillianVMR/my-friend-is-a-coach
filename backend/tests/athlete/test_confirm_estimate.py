"""Confirming the FTP as our estimate, which it has to be at that moment (spec 3.1, 8.2).

Every ride and value here is made up. The estimate is 95% of the best 20
minutes of the 90 days that end today, worked out beside each ride.
"""

import itertools
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION, POWER_CURVE
from app.athlete.thresholds import Kind, NotOurEstimate, Refused, Source, confirm
from app.db.models import Activity, ActivityCurve, Athlete, Threshold

pytestmark = pytest.mark.db

# Noon in São Paulo, the athlete's time zone: today is 2026-12-01 there.
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 1)

NOT_OURS = "That is not our estimate any more. Look at what your rides show again"

NUMBERS = itertools.count(1)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
    return athlete


def add_ride(
    engine: Engine, athlete: Athlete, *, days_ago: int, curve: dict[int, float], **values: Any
) -> None:
    """A trainer ride `days_ago` days before TODAY, computed by the current formulas."""
    day = TODAY - timedelta(days=days_ago)
    values.setdefault("model_version", MODEL_VERSION)
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            intervals_id=f"i{next(NUMBERS)}",
            sport="bike",
            type="VirtualRide",
            start_time=datetime(day.year, day.month, day.day, 10, 0, tzinfo=UTC),
            local_date=day,
            raw={},
            streams_fetched_at=NOW - timedelta(hours=1),
            **values,
        )
        session.add(activity)
        session.flush()
        session.add(
            ActivityCurve(
                activity_id=activity.id,
                kind=POWER_CURVE,
                durations=list(curve),
                best_values=list(curve.values()),
            )
        )


def claim(
    engine: Engine,
    athlete: Athlete,
    value: float,
    *,
    kind: Kind = "ftp",
    valid_from: date | None = None,
    source: Source = "estimated",
) -> bool:
    with Session(engine) as session, session.begin():
        return confirm(
            session,
            athlete,
            sport="bike",
            kind=kind,
            value=value,
            valid_from=valid_from,
            source=source,
            now=NOW,
        )


def refusal(
    engine: Engine,
    athlete: Athlete,
    refused: type[Refused] | type[NotOurEstimate],
    value: float,
    **said: Any,
) -> str:
    """The sentence `refused` carries. The transaction is committed: whatever was added stays."""
    # Caught inside the transaction, which then commits.
    with Session(engine) as session, session.begin(), pytest.raises(refused) as raised:
        confirm(
            session,
            athlete,
            sport="bike",
            kind=said.get("kind", "ftp"),
            value=value,
            valid_from=said.get("valid_from"),
            source=said.get("source", "estimated"),
            now=NOW,
        )
    error = raised.value
    assert isinstance(error, Refused | NotOurEstimate)
    return error.sentence


def stored(engine: Engine) -> list[tuple[str, float, str, date]]:
    with Session(engine) as session:
        return [
            (row.kind, row.value, row.source, row.valid_from)
            for row in session.scalars(select(Threshold).order_by(Threshold.id))
        ]


def test_the_ftp_confirmed_as_our_estimate_is_stored_as_ours(
    engine: Engine, athlete: Athlete
) -> None:
    # 260 * 0.95 = 247.
    add_ride(engine, athlete, days_ago=3, curve={300: 300.0, 1200: 260.0})

    assert claim(engine, athlete, 247) is True
    assert stored(engine) == [("ftp", 247.0, "estimated", TODAY)]


@pytest.mark.parametrize("value", [246, 248, 260])
def test_any_other_value_is_not_our_estimate_and_nothing_is_written(
    engine: Engine, athlete: Athlete, value: int
) -> None:
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})

    assert refusal(engine, athlete, NotOurEstimate, value) == NOT_OURS
    assert stored(engine) == []


def test_without_a_ride_that_reaches_20_minutes_there_is_no_estimate_to_confirm(
    engine: Engine, athlete: Athlete
) -> None:
    add_ride(engine, athlete, days_ago=3, curve={300: 300.0, 600: 280.0})

    assert refusal(engine, athlete, NotOurEstimate, 247) == NOT_OURS
    assert stored(engine) == []


@pytest.mark.parametrize(("kind", "value"), [("lthr", 165), ("max_hr", 188)])
def test_only_the_ftp_has_an_estimate_of_ours(
    engine: Engine, athlete: Athlete, kind: Kind, value: int
) -> None:
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})

    assert (
        refusal(engine, athlete, Refused, value, kind=kind)
        == "Only the FTP has an estimate of ours"
    )
    assert stored(engine) == []


def test_an_estimate_below_the_ftp_in_force_can_still_be_confirmed(
    engine: Engine, athlete: Athlete
) -> None:
    claim(engine, athlete, 280, valid_from=date(2026, 9, 1), source="manual")
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})

    assert claim(engine, athlete, 247) is True
    assert stored(engine) == [
        ("ftp", 280.0, "manual", date(2026, 9, 1)),
        ("ftp", 247.0, "estimated", TODAY),
    ]


def test_the_same_confirmation_twice_adds_nothing_the_second_time(
    engine: Engine, athlete: Athlete
) -> None:
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})

    assert claim(engine, athlete, 247) is True
    assert claim(engine, athlete, 247) is False
    assert stored(engine) == [("ftp", 247.0, "estimated", TODAY)]


def test_from_an_earlier_day_the_claim_is_held_against_the_90_days_ending_today(
    engine: Engine, athlete: Athlete
) -> None:
    # The 90 days that end on 2026-10-02 hold only the ride of 2026-08-23:
    # 300 * 0.95 = 285. The 90 days that end today hold only the other one.
    add_ride(engine, athlete, days_ago=100, curve={1200: 300.0})
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})
    earlier = TODAY - timedelta(days=60)

    assert refusal(engine, athlete, NotOurEstimate, 285, valid_from=earlier) == NOT_OURS
    assert claim(engine, athlete, 247, valid_from=earlier) is True
    assert stored(engine) == [("ftp", 247.0, "estimated", earlier)]


def test_a_value_that_cannot_be_is_refused_by_the_check_before_the_claim(
    engine: Engine, athlete: Athlete
) -> None:
    # 640 * 0.95 = 608: our estimate, and above what an FTP can be.
    add_ride(engine, athlete, days_ago=3, curve={1200: 640.0})

    assert refusal(engine, athlete, Refused, 608) == "An FTP is between 50 and 600 watts"
    assert stored(engine) == []


def test_a_ride_still_waiting_for_the_current_formulas_does_not_enter_the_estimate(
    engine: Engine, athlete: Athlete
) -> None:
    # Its 300 watts would make 285, but they come from older formulas.
    add_ride(engine, athlete, days_ago=2, curve={1200: 300.0}, model_version=MODEL_VERSION - 1)
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})

    assert refusal(engine, athlete, NotOurEstimate, 285) == NOT_OURS
    # And waiting does not hold the estimate back.
    assert claim(engine, athlete, 247) is True
    assert stored(engine) == [("ftp", 247.0, "estimated", TODAY)]


@pytest.mark.parametrize("source", ["manual", "imported"])
def test_a_value_typed_or_imported_needs_no_estimate(
    engine: Engine, athlete: Athlete, source: Source
) -> None:
    add_ride(engine, athlete, days_ago=3, curve={1200: 260.0})

    assert claim(engine, athlete, 250, source=source) is True
    assert claim(engine, athlete, 165, kind="lthr", source=source) is True
    assert stored(engine) == [("ftp", 250.0, source, TODAY), ("lthr", 165.0, source, TODAY)]
