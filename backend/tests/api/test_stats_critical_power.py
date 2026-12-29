"""The critical power of the power curve's last 90 days (spec 4.3, 8.2 and 16). Every ride is
made up, laid as the tests of the threshold proposals lay theirs: today is 1 December 2026."""

import math
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.athlete.compute import MODEL_VERSION
from app.db.models import Athlete
from tests.api import test_athlete
from tests.api.test_athlete import FIRST_DAY, PROPOSALS, TODAY, ride
from tests.api.test_readiness import every_statement
from tests.api.test_stats import POWER_CURVE

pytestmark = pytest.mark.db

server = test_athlete.server
clock = test_athlete.clock
anonymous = test_athlete.anonymous
api = test_athlete.api
athlete = test_athlete.athlete

NO_CRITICAL_POWER = (
    "Your rides with power of the last 90 days do not reach 3 of the durations from 3 to 15"
    " minutes, one of them 5 minutes or less and one 12 minutes or more, so there is no"
    " critical power to show"
)


def critical_power(api: TestClient) -> dict[str, Any]:
    response = api.get(POWER_CURVE)
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()["critical_power"]
    return found


def proposed(api: TestClient) -> dict[str, Any]:
    """The bike's FTP proposal, the first."""
    found: dict[str, Any] = api.get(PROPOSALS).json()["proposals"][0]
    return found


def test_the_fit_of_the_last_90_days_comes_with_its_efforts_and_its_curve(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Work of 90,000, 162,000 and 234,000 J in 5, 10 and 15 minutes: 240 W and 18,000 J.
    ride(engine, athlete, "2026-11-14", {60: 500.0, 300: 300.0, 600: 255.0})
    ride(engine, athlete, "2026-11-20", {600: 270.0, 900: 260.0, 1200: 250.0})

    assert critical_power(api) == {
        "first_day": FIRST_DAY,
        "last_day": TODAY,
        "fit": {
            "watts": 240,
            "w_prime_joules": 18_000,
            "efforts": [
                {"seconds": 300, "watts": 300.0, "day": "2026-11-14"},
                {"seconds": 600, "watts": 270.0, "day": "2026-11-20"},
                {"seconds": 900, "watts": 260.0, "day": "2026-11-20"},
            ],
            # 240 + 18,000 / t.
            "fitted": [
                {"seconds": 300, "watts": 300},
                {"seconds": 360, "watts": 290},
                {"seconds": 420, "watts": 283},
                {"seconds": 480, "watts": 278},
                {"seconds": 600, "watts": 270},
                {"seconds": 720, "watts": 265},
                {"seconds": 900, "watts": 260},
            ],
        },
        "no_fit": None,
    }


def test_with_too_few_efforts_there_is_the_sentence_and_the_period(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride(engine, athlete, "2026-11-20", {180: 350.0, 300: 310.0})

    assert critical_power(api) == {
        "first_day": FIRST_DAY,
        "last_day": TODAY,
        "fit": None,
        "no_fit": NO_CRITICAL_POWER,
    }


def test_the_sentence_is_in_the_language_asked_for(api: TestClient, athlete: Athlete) -> None:
    body = api.get(POWER_CURVE, headers={"Accept-Language": "pt-BR"}).json()

    assert body["critical_power"]["no_fit"] == (
        "Seus pedais com potência dos últimos 90 dias não cobrem 3 das durações entre 3 e 15"
        " minutos, sendo uma de 5 minutos ou menos e outra de 12 minutos ou mais, por isso não"
        " há potência crítica para mostrar"
    )


def test_a_ride_out_of_the_period_or_of_older_formulas_is_not_fitted(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    enough = {300: 300.0, 600: 270.0, 900: 260.0}
    ride(engine, athlete, "2026-09-02", enough)
    ride(engine, athlete, "2026-11-20", enough, model_version=MODEL_VERSION - 1)

    assert critical_power(api)["fit"] is None


@pytest.mark.parametrize(
    "best",
    [
        pytest.param({180: 351.3, 300: 312.8, 420: 290.1, 720: 268.9}, id="no 20 minutes"),
        pytest.param({240: 331.0, 600: 281.7, 900: 263.2, 1200: 255.0}, id="with 20 minutes"),
    ],
)
def test_it_is_the_critical_power_the_proposals_show(
    api: TestClient, engine: Engine, athlete: Athlete, best: dict[int, float]
) -> None:
    ride(engine, athlete, "2026-11-20", best)

    shown, held = critical_power(api)["fit"], proposed(api)

    assert shown["watts"] == math.floor(held["shorter"]["critical_power"] + 0.5)
    assert shown["efforts"] == held["shorter"]["efforts"]
    if 1200 in best:
        cross_check = held["estimate"]["cross_check"]
        assert shown["watts"] == math.floor(cross_check["critical_power"] + 0.5)
        assert shown["efforts"] == cross_check["efforts"]


def test_it_writes_nothing(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride(engine, athlete, "2026-11-20", {300: 300.0, 600: 270.0, 900: 260.0})
    # The first request after a start brings the accounts in.
    critical_power(api)

    with every_statement() as heard:
        assert critical_power(api)["fit"] is not None

    assert heard
    assert all(one.lstrip().upper().startswith("SELECT") for one in heard)
