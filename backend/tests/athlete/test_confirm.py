"""Confirming the run's and the swim's thresholds, stored by sport (spec 3.1, 6, 8.3, 8.4).

Every value here is made up. The athlete's time zone is the default, São
Paulo, where today is 2026-12-01 at NOW.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.availability import Sport
from app.athlete.thresholds import Kind, Refused, Source, confirm, confirmed
from app.db.models import Athlete, Threshold

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 1)

BELOW = "The LTHR has to be below the maximum heart rate that holds on that day"
ABOVE = "The maximum heart rate has to be above the LTHR that holds on that day"


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
    return athlete


def add(
    engine: Engine,
    athlete: Athlete,
    sport: Sport,
    kind: Kind,
    value: float,
    *,
    source: Source = "manual",
    valid_from: date | None = None,
) -> bool:
    with Session(engine) as session, session.begin():
        return confirm(
            session,
            athlete,
            sport=sport,
            kind=kind,
            value=value,
            valid_from=valid_from,
            source=source,
            now=NOW,
        )


def refusal(
    engine: Engine, athlete: Athlete, sport: Sport, kind: Kind, value: float, **said: Any
) -> str:
    """The sentence of the refusal. The transaction is committed: whatever was added stays."""
    with Session(engine) as session, session.begin(), pytest.raises(Refused) as raised:
        confirm(
            session,
            athlete,
            sport=sport,
            kind=kind,
            value=value,
            valid_from=said.get("valid_from"),
            source=said.get("source", "manual"),
            now=NOW,
        )
    return raised.value.sentence


def stored(engine: Engine) -> list[tuple[str, str, float, str, date]]:
    with Session(engine) as session:
        return [
            (row.sport, row.kind, row.value, row.source, row.valid_from)
            for row in session.scalars(select(Threshold).order_by(Threshold.id))
        ]


def read_back(engine: Engine, athlete: Athlete, sport: Sport) -> dict[str, list[float]]:
    with Session(engine) as session:
        return {
            kind: [one.value for one in values]
            for kind, values in confirmed(session, athlete.id, sport).items()
        }


def test_the_runs_and_the_swims_values_are_stored_with_their_sport_and_read_back_by_it(
    engine: Engine, athlete: Athlete
) -> None:
    # 4:05 per kilometre is 245 seconds; 1:40.5 per 100 m is 100.5.
    assert add(engine, athlete, "run", "threshold_pace", 245) is True
    assert add(engine, athlete, "run", "lthr", 170) is True
    assert add(engine, athlete, "swim", "css", 100.5) is True

    assert stored(engine) == [
        ("run", "threshold_pace", 245.0, "manual", TODAY),
        ("run", "lthr", 170.0, "manual", TODAY),
        ("swim", "css", 100.5, "manual", TODAY),
    ]
    assert read_back(engine, athlete, "run") == {"threshold_pace": [245.0], "lthr": [170.0]}
    assert read_back(engine, athlete, "swim") == {"css": [100.5]}
    assert read_back(engine, athlete, "bike") == {}


def test_the_bikes_values_are_not_read_as_the_runs(engine: Engine, athlete: Athlete) -> None:
    add(engine, athlete, "bike", "lthr", 160)
    add(engine, athlete, "bike", "max_hr", 185)

    assert read_back(engine, athlete, "run") == {}
    assert read_back(engine, athlete, "bike") == {"lthr": [160.0], "max_hr": [185.0]}


@pytest.mark.parametrize(
    ("sport", "kind", "value"),
    [("run", "threshold_pace", 245), ("run", "max_hr", 190), ("swim", "css", 100.5)],
)
def test_the_same_value_twice_writes_nothing_the_second_time(
    engine: Engine, athlete: Athlete, sport: Sport, kind: Kind, value: float
) -> None:
    assert add(engine, athlete, sport, kind, value) is True
    assert add(engine, athlete, sport, kind, value, source="imported") is False

    assert stored(engine) == [(sport, kind, float(value), "manual", TODAY)]


def test_the_same_value_for_another_sport_is_a_value_of_its_own(
    engine: Engine, athlete: Athlete
) -> None:
    assert add(engine, athlete, "bike", "lthr", 165) is True
    assert add(engine, athlete, "run", "lthr", 165) is True

    assert [row[:3] for row in stored(engine)] == [("bike", "lthr", 165.0), ("run", "lthr", 165.0)]


@pytest.mark.parametrize(
    ("sport", "kind", "value"),
    [
        ("run", "lthr", 170),
        ("run", "max_hr", 190),
        ("swim", "lthr", 150),
        ("swim", "max_hr", 180),
    ],
)
def test_only_the_bikes_ftp_the_runs_threshold_pace_and_the_swims_css_have_an_estimate_of_ours(
    engine: Engine, athlete: Athlete, sport: Sport, kind: Kind, value: float
) -> None:
    sentence = refusal(engine, athlete, sport, kind, value, source="estimated")

    assert sentence == (
        "Only the FTP, the run's threshold pace and the swim's CSS have an estimate of ours"
    )
    assert stored(engine) == []


def test_the_runs_lthr_is_held_against_the_runs_maximum_heart_rate(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, "run", "max_hr", 190)

    assert refusal(engine, athlete, "run", "lthr", 190) == BELOW
    assert add(engine, athlete, "run", "lthr", 175) is True
    assert refusal(engine, athlete, "run", "max_hr", 175) == ABOVE


def test_the_swims_lthr_is_held_against_the_swims_maximum_heart_rate(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, "swim", "max_hr", 180)

    assert refusal(engine, athlete, "swim", "lthr", 180) == BELOW
    assert add(engine, athlete, "swim", "lthr", 150) is True
    assert refusal(engine, athlete, "swim", "max_hr", 150) == ABOVE
    assert read_back(engine, athlete, "swim") == {"max_hr": [180.0], "lthr": [150.0]}


def test_the_swims_heart_rates_are_held_against_no_other_sports(
    engine: Engine, athlete: Athlete
) -> None:
    # The bike's and the run's maxima below the swim's LTHR, their LTHRs above
    # the swim's maximum: each sport's heart rates are its own.
    add(engine, athlete, "bike", "max_hr", 140)
    add(engine, athlete, "run", "max_hr", 140)
    add(engine, athlete, "bike", "lthr", 130)
    add(engine, athlete, "run", "lthr", 130)

    assert add(engine, athlete, "swim", "lthr", 150) is True
    assert add(engine, athlete, "swim", "max_hr", 180) is True
    # And the swim's do not hold the others back.
    assert add(engine, athlete, "run", "max_hr", 145) is True
    assert read_back(engine, athlete, "run") == {"max_hr": [140.0, 145.0], "lthr": [130.0]}


def test_the_runs_lthr_is_not_held_against_the_bikes_maximum_heart_rate(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, "bike", "max_hr", 160)

    # Above the bike's maximum, and taken: the two sports' heart rates are apart.
    assert add(engine, athlete, "run", "lthr", 170) is True
    # And a run maximum below the bike's LTHR.
    add(engine, athlete, "bike", "lthr", 150)
    assert add(engine, athlete, "run", "max_hr", 180) is True


def test_the_bikes_lthr_is_not_held_against_the_runs_maximum_heart_rate(
    engine: Engine, athlete: Athlete
) -> None:
    add(engine, athlete, "run", "max_hr", 160)
    add(engine, athlete, "run", "lthr", 150)

    assert add(engine, athlete, "bike", "lthr", 170) is True
    assert add(engine, athlete, "bike", "max_hr", 175) is True
    # The bike's own still are held against each other.
    assert refusal(engine, athlete, "bike", "lthr", 175) == BELOW


@pytest.mark.parametrize(
    ("sport", "kind"), [("swim", "ftp"), ("swim", "threshold_pace"), ("run", "ftp")]
)
def test_a_pair_that_is_not_a_threshold_is_refused_and_nothing_is_written(
    engine: Engine, athlete: Athlete, sport: Sport, kind: Kind
) -> None:
    assert refusal(engine, athlete, sport, kind, 165) == "That sport has no such threshold"
    assert stored(engine) == []
