"""Strength is told apart in Statistics' volume and changes no number (spec 4.3).
Every value here is made up."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import MODEL_VERSION
from app.athlete.daily import rebuild_daily_load
from app.db.models import Activity, Athlete, DailyLoad, WellnessDay
from app.ingestion.encoding import encode_hr_time
from tests.accounts import TwoAccounts
from tests.api import test_calendar
from tests.api.test_calendar import CALENDAR, NOW, add
from tests.api.test_stats_volume import volume
from tests.ingestion.fit_files import activity, after, file_id, fit_file, session

pytestmark = pytest.mark.db

anonymous = test_calendar.anonymous
api = test_calendar.api
athlete = test_calendar.athlete

MONDAY = date(2026, 11, 23)
TUESDAY = date(2026, 11, 24)
SUNDAY = date(2026, 11, 29)

# An hour at 160 bpm.
AN_HOUR = encode_hr_time([0.0] * 160 + [3600.0])


def exactly(expected: Any) -> Any:
    """The same number but for the last bit, which a machine's own `exp` may change."""
    return pytest.approx(expected, rel=1e-12, abs=0)


def a_week_with_strength(engine: Engine, athlete: Athlete) -> None:
    """A ride on Monday; on Tuesday strength and Pilates, each with a time at each heart rate
    and the heart rates Intervals.icu recorded, so each has a load of ours that is not
    counted. The loads and then the daily series are rebuilt, as after a sync."""
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).hr_weighting = 1.92
        session.add(WellnessDay(athlete_id=athlete.id, local_date=TUESDAY, resting_hr=50))
    add(engine, athlete, MONDAY, intervals_id="ride", intervals_load=60, moving_seconds=3600)
    for at, name, kind, load in (
        ("10:00", "strength", "WeightTraining", 42),
        ("18:00", "pilates", "Pilates", 21),
    ):
        add(
            engine,
            athlete,
            TUESDAY,
            at=at,
            intervals_id=name,
            sport="other",
            type=kind,
            intervals_load=load,
            moving_seconds=2700,
            hr_time=AN_HOUR,
            model_version=MODEL_VERSION,
            intervals_lthr=150.0,
            intervals_max_hr=190.0,
        )
    rebuild_activity_loads(engine, athlete.id)
    rebuild_daily_load(engine, athlete.id, now=NOW)


# The numbers below were read from the code as it was before strength was told apart
# (`e1d0b484`), on this same week. None of them may follow from what a screen names.


def test_the_stored_loads_and_the_daily_series_are_what_they_were(
    engine: Engine, athlete: Athlete
) -> None:
    a_week_with_strength(engine, athlete)

    with Session(engine) as session:
        loads = {
            row.intervals_id: (row.sport, row.load, row.load_hr_source)
            for row in session.scalars(select(Activity))
        }
        series = {
            (row.sport, row.local_date): (
                row.load,
                row.fitness_load,
                row.fitness,
                row.fatigue,
                row.form,
            )
            for row in session.scalars(select(DailyLoad))
        }
    # 100 x 1.1 x e^(1.92 x 10 / 140), on the heart rates Intervals.icu recorded.
    assert loads == {
        "ride": ("bike", None, None),
        "strength": ("other", exactly(126.16911920975221), "intervals"),
        "pilates": ("other", exactly(126.16911920975221), "intervals"),
    }
    assert {sport for sport, _ in series} == {"all", "bike", "other"}
    # Strength's 42 is in Tuesday's load and not in what counts toward fitness.
    expected = {
        ("all", TUESDAY): (63.0, 21.0, 1.8725784894288817, 15.310728716232301, -13.438150226803419),
        ("all", SUNDAY): (0.0, 0.0, 1.6624106261583718, 7.495239544770658, -5.832828918612286),
        ("bike", TUESDAY): (0.0, 0.0, 1.3784839091259904, 6.924036400493742, -5.545552491367752),
        ("bike", SUNDAY): (0.0, 0.0, 1.2237704915740517, 3.3896042703304574, -2.1658337787564057),
        ("other", TUESDAY): (63.0, 21.0, 0.49409458030289144, 8.38669231573856, -7.892597735435669),
        ("other", SUNDAY): (0.0, 0.0, 0.43864013458432016, 4.1056352744402, -3.6669951398558798),
    }
    assert {key: series[key] for key in expected} == {
        key: exactly(numbers) for key, numbers in expected.items()
    }


def test_the_weeks_totals_are_what_they_were(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    a_week_with_strength(engine, athlete)
    period = {"from": MONDAY.isoformat(), "to": MONDAY.isoformat()}

    (week,) = api.get(CALENDAR, params=period).json()["weeks"]
    ours = volume(api, 2)["weeks"][0]

    assert week["summary"] == {
        "activities": 3,
        "seconds": 9000,
        "load": 123.0,
        "load_sources": {"ours": 0, "total": 3},
        "fitness": exactly(1.6624106261583718),
        "fatigue": exactly(7.495239544770658),
        "form": exactly(-5.832828918612286),
        "as_of": "2026-11-29",
    }
    assert (ours["activities"], ours["seconds"], ours["load"]) == (3, 9000, 123.0)
    assert (ours["four_weeks"]["seconds"], ours["four_weeks"]["load"]) == (2250, 30.75)
    # The two parts are what the other sports were: 2 activities, 5400 s and a load of 63.
    assert ours["by_sport"][1:] == [
        {"sport": "strength", "activities": 1, "seconds": 2700, "load": 42.0},
        {"sport": "other", "activities": 1, "seconds": 2700, "load": 21.0},
    ]


def test_an_upload_of_strength_is_strength_in_the_volume(two: TwoAccounts) -> None:
    two.app.state.clock = lambda: NOW
    values = {"total_elapsed_time": 1800.0, "total_timer_time": 1800.0}
    data = fit_file(
        [file_id(), session("training", "strength_training", **values), activity(after(1800))]
    )

    sent = two.owner.post("/api/v1/activities/files", content=data)
    assert sent.status_code == 200, sent.text
    (stored,) = sent.json()["activities"]

    period = {"from": stored["day"], "to": stored["day"]}
    (week,) = two.owner.get(CALENDAR, params=period).json()["weeks"]
    (card,) = [one for day in week["days"] for one in day["activities"]]
    assert (card["intervals_id"], card["type"]) == (None, "WeightTraining")
    # The Calendar and the activity's own page say its type, as before, and gain no field.
    assert "strength" not in card
    detail = two.owner.get(f"/api/v1/activities/{stored['id']}").json()
    assert detail["type"] == "WeightTraining"
    assert "strength" not in detail
    body = volume(two.owner, 52)
    assert body["sports"] == ["strength"]
    assert sum(one["by_sport"][0]["seconds"] for one in body["weeks"]) == 1800
