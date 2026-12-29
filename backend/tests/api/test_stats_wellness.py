"""The recovery signals over time (spec 4.3, 8.7 and 16). Every wellness day is made up: the
history of `tests.athlete.test_recovery`, laid on the days before Tuesday 1 December 2026,
today for the athlete, as the readiness tests have it."""

import math
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Athlete
from tests.api import test_calendar, test_readiness
from tests.api.test_readiness import (
    TODAY,
    TODAYS_WEEK,
    amber_today,
    every_statement,
    readiness_of,
    red_today,
    store,
)
from tests.athlete.test_recovery import Values, history

pytestmark = pytest.mark.db

anonymous = test_calendar.anonymous
api = test_readiness.api
athlete = test_readiness.athlete

WELLNESS = "/api/v1/stats/wellness"

# What is answered whatever the days, and before the first sync.
FIXED = {
    "label": "Decision support, not a medical judgment.",
    "flagged": {
        "hrv": "HRV below your usual range.",
        "resting_hr": "Resting heart rate above your usual range.",
        "sleep": "Sleep more than 90 minutes below your usual.",
    },
    "not_enough": {
        "baseline": "Not enough data yet: a signal needs 21 days.",
        "recent": "Not enough nights for an average: it needs 4 of the 7 that end with this one.",
    },
    "rules": {
        "baseline_days": 60,
        "sleep_baseline_days": 30,
        "baseline_least": 21,
        "recent_days": 7,
        "recent_least": 4,
        "band_deviations": 1,
        "sleep_shortfall_minutes": 90,
    },
    "after_altitude": "The day before held a session marked at altitude.",
}


def wellness(api: TestClient, days: int | None = None) -> dict[str, Any]:
    response = api.get(WELLNESS, params={} if days is None else {"days": days})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- asking -----------------------------------------------------------------------------------


def test_nobody_logged_in_is_refused(anonymous: TestClient) -> None:
    assert anonymous.get(WELLNESS).status_code == 401


def test_no_athlete_answers_no_day_and_what_never_changes(api: TestClient) -> None:
    assert wellness(api) == {"today": None, "days": [], **FIXED}


@pytest.mark.parametrize("days", [0, 367])
def test_days_out_of_range_is_refused(api: TestClient, athlete: Athlete, days: int) -> None:
    assert api.get(WELLNESS, params={"days": days}).status_code == 422


@pytest.mark.parametrize(("asked", "answered"), [(None, 90), (1, 1), (366, 366)])
def test_the_days_are_every_day_up_to_today(
    api: TestClient, athlete: Athlete, asked: int | None, answered: int
) -> None:
    body = wellness(api, asked)

    assert body["today"] == TODAY.isoformat()
    assert [one["day"] for one in body["days"]] == [
        (TODAY - timedelta(days=back)).isoformat() for back in reversed(range(answered))
    ]


def test_today_is_the_athletes_own_day(api: TestClient, athlete: Athlete) -> None:
    # Two in the morning of 7 December in UTC is still the 6th where she lives.
    api.app.state.clock = lambda: datetime(2026, 12, 7, 2, 0, tzinfo=UTC)  # type: ignore[attr-defined]

    body = wellness(api, 1)

    assert (body["today"], body["days"][0]["day"]) == ("2026-12-06", "2026-12-06")


def test_the_sentences_are_in_the_language_asked_for(api: TestClient) -> None:
    body = api.get(WELLNESS, headers={"Accept-Language": "pt-BR"}).json()

    assert body["label"] == "Apoio à decisão, não avaliação médica."
    assert body["flagged"] == {
        "hrv": "HRV abaixo da sua faixa habitual.",
        "resting_hr": "Frequência cardíaca em repouso acima da sua faixa habitual.",
        "sleep": "Sono mais de 90 minutos abaixo do seu habitual.",
    }
    assert body["not_enough"] == {
        "baseline": "Ainda não há dados suficientes: um sinal precisa de 21 dias.",
        "recent": (
            "Não há noites suficientes para uma média:"
            " são necessárias 4 das 7 que terminam com esta."
        ),
    }


# --- a day ------------------------------------------------------------------------------------


def test_a_day_answers_what_was_recorded_and_its_lines(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())

    body = wellness(api, 1)

    # Worked out by hand in `tests.athlete.test_recovery`: HRV's logarithms have a mean of
    # 4.0 and a deviation of 0.125, and a recent mean of 3.90625; today's resting heart rate
    # of 52 makes a recent mean of 51.25, 51.2 to one decimal (a half goes to the even).
    assert body == {
        "today": "2026-12-01",
        **FIXED,
        "days": [
            {
                "day": "2026-12-01",
                "hrv": {
                    # As stored, not rounded.
                    "value": math.exp(4.0),
                    "recent": round(math.exp(3.90625), 1),
                    "low": round(math.exp(3.875), 1),
                    "high": round(math.exp(4.125), 1),
                    "state": "fine",
                },
                "resting_hr": {
                    "value": 52,
                    "recent": 51.2,
                    "low": 49,
                    "high": 51,
                    "state": "flagged",
                },
                "sleep": {
                    "seconds": 28_800,
                    "usual": 28_800,
                    "short_under": 23_400,
                    "state": "fine",
                },
                "after_altitude": False,
            }
        ],
    }
    assert [body["days"][0]["hrv"][name] for name in ("recent", "low", "high")] == [
        49.7,
        48.2,
        61.9,
    ]


def test_a_day_with_no_record_has_no_value_and_keeps_its_lines(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    days = history()
    # Four values in the seven days up to yesterday, and nothing today.
    days[4] = {"resting_hr": 51}
    del days[0]
    store(engine, athlete, days)

    today = wellness(api, 1)["days"][0]

    assert today["resting_hr"]["value"] is None
    assert today["resting_hr"]["recent"] == 51
    assert today["resting_hr"]["low"] is not None
    assert today["hrv"]["value"] is None
    assert today["sleep"] == {
        "seconds": None,
        "usual": 28_800,
        "short_under": 23_400,
        "state": "not_enough_data",
    }


def test_the_first_days_have_values_and_no_line(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, {0: {"hrv": 61.5, "resting_hr": 49, "sleep_seconds": 27_013}})

    before, today = wellness(api, 2)["days"]

    nothing = {"recent": None, "low": None, "high": None, "state": "not_enough_data"}
    no_night = {"usual": None, "short_under": None, "state": "not_enough_data"}
    assert today == {
        "day": "2026-12-01",
        "hrv": {"value": 61.5, **nothing},
        "resting_hr": {"value": 49, **nothing},
        "sleep": {"seconds": 27_013, **no_night},
        "after_altitude": False,
    }
    assert before == {
        "day": "2026-11-30",
        "hrv": {"value": None, **nothing},
        "resting_hr": {"value": None, **nothing},
        "sleep": {"seconds": None, **no_night},
        "after_altitude": False,
    }


def test_an_hrv_of_zero_is_no_value(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    store(engine, athlete, {0: {"hrv": 0.0, "resting_hr": 49}})

    assert wellness(api, 1)["days"][0]["hrv"]["value"] is None


def test_a_line_between_two_seconds_is_answered_in_whole_ones(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # 21 nights adding up to 21 x 28,800 + 13: a mean of 28,800.62.
    nights: dict[int, Values] = {back: {"sleep_seconds": 28_800} for back in range(1, 22)}
    nights[1] = {"sleep_seconds": 28_813}
    store(engine, athlete, nights)

    sleep = wellness(api, 1)["days"][0]["sleep"]

    assert (sleep["usual"], sleep["short_under"]) == (28_801, 23_401)


def test_the_first_day_answered_reads_the_whole_of_its_baseline(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(engine, athlete, amber_today())
    alone = wellness(api, 1)["days"][0]

    # The same day, as the first and as the last of a longer period.
    api.app.state.clock = lambda: test_readiness.NOW + timedelta(days=9)  # type: ignore[attr-defined]
    assert wellness(api, 10)["days"][0] == alone
    api.app.state.clock = lambda: test_readiness.NOW  # type: ignore[attr-defined]
    assert wellness(api, 366)["days"][-1] == alone


# --- readiness --------------------------------------------------------------------------------


def all_but_today() -> dict[int, Values]:
    days = red_today()
    del days[0]
    return days


@pytest.mark.parametrize("days", [history, amber_today, red_today, all_but_today])
def test_the_day_readiness_judges_has_the_same_states(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    days: Callable[[], dict[int, Values]],
) -> None:
    store(engine, athlete, days())

    judged = readiness_of(api, TODAYS_WEEK)

    (same,) = [one for one in wellness(api, 7)["days"] if one["day"] == judged["day"]]
    assert {one["signal"]: one["state"] for one in judged["signals"]} == {
        signal: same[signal]["state"] for signal in ("hrv", "resting_hr", "sleep")
    }


def test_a_short_last_night_is_said_apart_from_any_other(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    days = history()
    days[0]["sleep_seconds"] = 20_000
    store(engine, athlete, days)

    calendar = readiness_of(api, TODAYS_WEEK)
    body = wellness(api, 1)

    assert calendar["sentence"] == "Last night's sleep more than 90 minutes below your usual."
    assert body["days"][0]["sleep"]["state"] == "flagged"
    assert body["flagged"]["sleep"] == "Sleep more than 90 minutes below your usual."


# --- what it asks -----------------------------------------------------------------------------


def test_it_reads_the_wellness_days_once_whatever_the_period_and_writes_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    store(
        engine,
        athlete,
        {back: {"hrv": 60.0 + back % 7, "resting_hr": 50 + back % 5} for back in range(430)},
    )

    def rows() -> dict[str, list[str]]:
        with Session(engine) as session:
            return {
                table.name: sorted(str(tuple(row)) for row in session.execute(select(table)))
                for table in Base.metadata.sorted_tables
            }

    # The first request after a start brings the accounts in.
    wellness(api, 1)
    before = rows()
    with every_statement() as a_day:
        wellness(api, 1)
    with every_statement() as a_year:
        year = wellness(api, 366)

    # The first day has its lines too: the 60 days before it were read.
    assert year["days"][0]["day"] == date(2025, 12, 1).isoformat()
    assert year["days"][0]["hrv"]["state"] != "not_enough_data"
    assert a_year == a_day
    assert len([one for one in a_year if "wellness_day" in one]) == 1
    assert all(one.lstrip().upper().startswith("SELECT") for one in a_year)
    assert rows() == before
