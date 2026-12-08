"""The tool `get_load_history` (spec 15). Every day and number here is made up."""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.api.athlete import NO_ATHLETE
from app.api.stats import PERIOD_ENDS_BEFORE_IT_STARTS
from app.chat.tools.load_history import GET_LOAD_HISTORY, PERIOD_TOO_LONG
from app.methodology.loader import Installed
from tests.chat.tools.world import Rows, call, read, refusal

pytestmark = pytest.mark.db


def period(first: date, last: date, series: str = "all") -> dict[str, str]:
    return {"first_day": first.isoformat(), "last_day": last.isoformat(), "series": series}


def test_a_period_is_its_stored_days(engine: Engine, installed: Installed, rows: Rows) -> None:
    assert call(
        engine,
        installed,
        rows.athlete_id,
        GET_LOAD_HISTORY,
        period(date(2027, 1, 1), date(2027, 1, 13)),
    ) == {
        "series": "all",
        "series_there_are": ["all", "bike"],
        "stored_first_day": "2027-01-09",
        "stored_last_day": "2027-01-13",
        # Neither day has a day a week before it, so each ramp is its fitness.
        "days": [
            {
                "day": "2027-01-09",
                "load": 230.0,
                "fitness": 44.0,
                "fatigue": 0.0,
                "form": 44.0,
                "ramp": 44.0,
            },
            {
                "day": "2027-01-13",
                "load": 60.0,
                "fitness": 45.0,
                "fatigue": 0.0,
                "form": 45.0,
                "ramp": 45.0,
            },
        ],
    }


def test_a_period_is_the_statistics_screens(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    for first, last, series in (
        (date(2027, 1, 10), date(2027, 1, 13), "bike"),
        (date(2026, 7, 18), date(2027, 1, 13), "all"),
        (date(2027, 1, 14), date(2027, 1, 20), "all"),
    ):
        screen = read(
            api,
            "/api/v1/stats/load",
            sport=series,
            **{"from": first.isoformat(), "to": last.isoformat()},
        )
        assert call(
            engine, installed, rows.athlete_id, GET_LOAD_HISTORY, period(first, last, series)
        ) == {
            "series": screen["sport"],
            "series_there_are": screen["sports"],
            "stored_first_day": screen["first_day"],
            "stored_last_day": screen["last_day"],
            "days": screen["days"],
        }


def test_180_days_both_included_are_answered_and_one_more_is_refused(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    last = date(2027, 1, 13)
    first = last - timedelta(days=179)

    call(engine, installed, rows.athlete_id, GET_LOAD_HISTORY, period(first, last))
    assert (
        refusal(
            engine,
            installed,
            rows.athlete_id,
            GET_LOAD_HISTORY,
            period(first - timedelta(days=1), last),
        )
        == PERIOD_TOO_LONG
    )


def test_a_period_that_ends_before_it_starts_is_refused(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    assert (
        refusal(
            engine,
            installed,
            rows.athlete_id,
            GET_LOAD_HISTORY,
            period(date(2027, 1, 13), date(2027, 1, 12)),
        )
        == PERIOD_ENDS_BEFORE_IT_STARTS
    )


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert (
        refusal(
            engine,
            installed,
            uuid.uuid7(),
            GET_LOAD_HISTORY,
            period(date(2027, 1, 1), date(2027, 1, 13)),
        )
        == NO_ATHLETE
    )
